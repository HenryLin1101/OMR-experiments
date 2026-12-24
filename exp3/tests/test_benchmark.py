import json
import tempfile
import unittest
from pathlib import Path
from omrbench.core import read_manifest, notation_metrics, event_f1
from omrbench.demo import create_demo


class BenchmarkTest(unittest.TestCase):
    def test_parallel_cached_case_merge_preserves_scores_and_native(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('cached_parallel', 'scripts/run_cached_decoder_parallel.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            source, target = Path(temp)/'old', Path(temp)/'new'
            pred = source/'predictions'/'decoder'/'case'
            ref = source/'references'/'case'
            pred.mkdir(parents=True)
            ref.mkdir(parents=True)
            native = pred/'native.lmx'
            native.write_text('measure C4 quarter')
            row = dict(id='case', native=str(native), omr_ned=0.25)
            (pred/'result.json').write_text(json.dumps(row))
            (ref/'result.json').write_text(json.dumps(dict(image=str(ref/'input.png'))))
            result = module.merge_case(source, target, 'case', 'decoder')
            self.assertEqual(result['omr_ned'], 0.25)
            self.assertEqual(Path(result['native']).read_bytes(), native.read_bytes())
            self.assertEqual(json.loads((pred/'result.json').read_text()), row)
            self.assertEqual(result['native'], str(target/'predictions'/'decoder'/'case'/'native.lmx'))

    def test_decoder_audit_detects_negative_time_without_repairing(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('decoder_audit', 'scripts/analyze_decoder_ablation.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'timing.musicxml'
            xml = ('<score-partwise><part><measure>'
                   '<note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration></note>'
                   '<backup><duration>2</duration></backup>'
                   '<note><pitch><step>D</step><octave>4</octave></pitch><duration>1</duration></note>'
                   '</measure></part></score-partwise>')
            path.write_text(xml)
            self.assertEqual(module.temporal_audit(path),
                dict(negative_cursor_positions=1, negative_note_positions=1))
            self.assertEqual(path.read_text(), xml)
            path.write_text(xml.replace('<backup><duration>2', '<backup><duration>1'))
            self.assertEqual(module.temporal_audit(path), {})

    def test_cached_zeus_output_rejects_modified_native(self):
        import hashlib
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = root/'saved.lmx'
            native.write_text('measure C4 quarter')
            row = dict(id='sample', model='zeus-lmx', native=str(native),
                       native_sha256=hashlib.sha256(native.read_bytes()).hexdigest())
            (root/'results.json').write_text(json.dumps([row]))
            target = root/'copied.lmx'
            command = [sys.executable, 'adapters/reuse_zeus_output.py', '--run', str(root),
                       '--id', 'sample', '--output', str(target)]
            subprocess.run(command, check=True)
            self.assertEqual(target.read_bytes(), native.read_bytes())
            metadata = json.loads(Path(str(target)+'.metadata.json').read_text())
            self.assertFalse(metadata['inference_performed'])
            target.unlink()
            native.write_text('measure C5 quarter')
            done = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn('differs from the recorded inference', done.stderr)
            self.assertFalse(target.exists())

    def test_gold_conversion_preserves_prediction_failure_log(self):
        import sys
        from music21 import stream, note
        from omrbench.core import convert
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bad = root / 'bad.txt'
            bad.write_text('bad')
            score = stream.Score()
            part = stream.Part()
            part.append(note.Note('C4'))
            score.append(part)
            gold = root / 'gold.musicxml'
            score.write('musicxml', fp=str(gold))
            converter = root / 'converter.py'
            converter.write_text('import sys, shutil\nfrom pathlib import Path\n'
                'if Path(sys.argv[1]).read_text() == "bad":\n'
                '    print("native prediction failed", file=sys.stderr)\n'
                '    sys.exit(1)\n'
                'shutil.copyfile(sys.argv[1], sys.argv[2])\n')
            command = [sys.executable, str(converter), '{input}', '{output}']
            with self.assertRaises(RuntimeError):
                convert(bad, 'lmx', root / 'prediction.musicxml', command)
            convert(gold, 'lmx', root / 'gold-roundtrip.musicxml', command)
            self.assertIn('native prediction failed',
                (root / 'prediction-conversion-log' / 'stderr.log').read_text())
            self.assertEqual((root / 'gold-roundtrip-conversion-log' / 'stderr.log').read_text(), '')

    def test_full_pipeline_retains_failures_and_hides_model_names(self):
        with tempfile.TemporaryDirectory() as temp:
            run = create_demo(Path(temp)/"demo")
            results = json.loads((run/"results.json").read_text())
            perfect, wrong, invalid = results
            self.assertEqual(perfect["omr_ned"],0)
            self.assertEqual(perfect["note_f1"],1)
            self.assertEqual(perfect["measure_f1"],1)
            self.assertGreater(wrong["omr_ned"],0)
            self.assertEqual(wrong["note_f1"],0)
            self.assertEqual(invalid["conversion_status"],"failed")
            self.assertEqual(invalid["metric_status"],"not_run")
            summaries = json.loads((run/"summary.json").read_text())
            self.assertEqual(summaries[-1]["mean_omr_ned_failure_as_1"],1)
            report = (run/"review.html").read_text(encoding="utf-8")
            self.assertIn("data:image/svg+xml;base64,",report)
            for row in results:
                self.assertNotIn(row["model"],report)

    def test_score_leakage_and_duplicate_ids_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            f=root/"fixture.txt"
            f.write_text("fixture")
            row={"id":"a","score_id":"same","dataset":"x","revision":"1","split":"train","texture":"mono","condition":"clean","scope":"system","image":str(f),"reference":str(f)}
            manifest=root/"manifest.jsonl"
            manifest.write_text(json.dumps(row)+"\n"+json.dumps({**row,"id":"b","split":"test"}))
            with self.assertRaisesRegex(ValueError,"leakage"):
                read_manifest(manifest)
            manifest.write_text(json.dumps(row)+"\n"+json.dumps(row))
            with self.assertRaisesRegex(ValueError,"duplicate"):
                read_manifest(manifest)

    def test_smt_fixed_header_restoration_retains_notes(self):
        import subprocess
        import sys
        from omrbench.core import parse_score
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            body="*clefF4\t*clefG2\n*M4/4\t*M4/4\n1C\t1c\n*-\t*-\n"
            native=root/"native.krn";native.write_text(body)
            output=root/"prediction.musicxml"
            subprocess.run([sys.executable,"adapters/convert_smt_kern.py","--spines","2",str(native),str(output)],check=True)
            self.assertEqual(len(parse_score(output).recurse().notes),2)
            self.assertTrue((root/"prediction.restored.krn").is_file())
            self.assertEqual(native.read_text(),body)

    def test_kern_structure_check_names_first_error(self):
        import subprocess
        import sys
        from omrbench.kern import check, describe
        valid="*clefF4\t*clefG2\n*^\t*\n4C\t4E\t4c\n*v\t*v\t*\n=\t=\n*-\t*-\n"
        found,stats=check(valid)
        self.assertEqual(found,{})
        self.assertTrue(stats["terminated"])
        self.assertEqual(stats["notes"],3)
        broken="*clefF4\t*clefG2\n*v\t*v\n4C\t4c\n*-\n"
        self.assertEqual(describe(broken),"field_count_mismatch at line 4: expected 1, found 2: 4C\t4c")
        with tempfile.TemporaryDirectory() as temp:
            native=Path(temp)/"native.krn";native.write_text(broken)
            done=subprocess.run([sys.executable,"adapters/convert_smt_kern.py","--spines","2",str(native),str(Path(temp)/"out.musicxml")],capture_output=True,text=True)
            self.assertNotEqual(done.returncode,0)
            self.assertIn("kern structure: field_count_mismatch at line 4",done.stderr)

    def test_measure_f1_contains_early_rhythm_error(self):
        from music21 import stream, note, meter
        from omrbench.core import measure_f1
        def write(first_length, target):
            part = stream.Part()
            for number in range(1, 5):
                measure = stream.Measure(number=number)
                if number == 1:
                    measure.append(meter.TimeSignature('4/4'))
                for k, pitch in enumerate(['C4', 'D4', 'E4', 'F4']):
                    measure.append(note.Note(pitch, quarterLength=first_length if number == 1 and k == 0 else 1))
                part.append(measure)
            score = stream.Score(); score.append(part); score.write('musicxml', fp=str(target))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write(1, root/'ref.musicxml'); write(2, root/'pred.musicxml')
            self.assertLess(event_f1(root/'pred.musicxml', root/'ref.musicxml')['note_f1'], 0.3)
            # Only measure 1 is wrong: 12 of 16 notes still match.
            self.assertEqual(measure_f1(root/'pred.musicxml', root/'ref.musicxml')['measure_f1'], 0.75)
            self.assertEqual(measure_f1(root/'ref.musicxml', root/'ref.musicxml')['measure_f1'], 1)

    def test_bootstrap_resamples_compositions(self):
        import importlib.util
        import numpy as np
        spec = importlib.util.spec_from_file_location('bootstrap_ci', 'scripts/bootstrap_ci.py')
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        rows = [dict(composition='a', v=0.2), dict(composition='a', v=0.4), dict(composition='b', v=0.9)]
        cluster = module.clusters(rows, lambda r: r['v'])
        draws = np.array([[1, 1], [2, 0], [0, 2]])
        result = module.interval(cluster, ['a', 'b'], draws)
        # Ratio of sums over samples, not a mean of composition means.
        self.assertAlmostEqual(result['estimate'], 0.5)
        self.assertEqual((result['n'], result['compositions']), (3, 2))
        self.assertAlmostEqual(result['low'], np.percentile([0.5, 0.3, 0.9], 2.5))
        self.assertIsNone(module.interval(module.clusters(rows, lambda r: None), ['a', 'b'], draws))

    def test_ties_equal_for_events_but_not_notation(self):
        from music21 import stream, note, tie
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            a=stream.Score(); p=stream.Part()
            n=note.Note('C4',quarterLength=1); n.tie=tie.Tie('start');p.append(n)
            n=note.Note('C4',quarterLength=1); n.tie=tie.Tie('stop');p.append(n)
            a.append(p);a.write('musicxml',fp=str(root/'a.musicxml'))
            b=stream.Score();p=stream.Part();p.append(note.Note('C4',quarterLength=2));b.append(p);b.write('musicxml',fp=str(root/'b.musicxml'))
            self.assertEqual(event_f1(root/'a.musicxml',root/'b.musicxml')["note_f1"],1)
            self.assertGreater(notation_metrics(root/'a.musicxml',root/'b.musicxml')["omr_ned"],0)

if __name__ == '__main__':
    unittest.main()
