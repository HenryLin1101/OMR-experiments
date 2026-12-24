"""Official model APIs behind a common file-in/file-out interface.
Run in each model's own environment. No benchmark gold labels are accepted.
"""
import argparse
import json
import sys
import subprocess
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("model", choices=["smt","legato","zeus"])
parser.add_argument("--repo")
parser.add_argument("--checkpoint", required=True)
parser.add_argument("--revision")
parser.add_argument("--image", required=True)
parser.add_argument("--output", required=True)
parser.add_argument("--device", default="cuda")
parser.add_argument("--beams", type=int, default=1)
parser.add_argument("--max-length", type=int, default=2048)
parser.add_argument("--fp16", action="store_true")
parser.add_argument("--upscale", action="store_true", help="SMT: also enlarge inputs smaller than checkpoint maxw/maxh")
args = parser.parse_args()
if args.repo:
    sys.path.insert(0, str(Path(args.repo).resolve()))
start = time.perf_counter()
metadata = {"model":args.model,"checkpoint":args.checkpoint,"revision":args.revision,"device":args.device,"beams":args.beams,"max_length":args.max_length,"fp16":args.fp16}
if args.repo:
    revision = subprocess.run(["git","-C",args.repo,"rev-parse","HEAD"],capture_output=True,text=True)
    metadata["source_commit"] = revision.stdout.strip() if revision.returncode == 0 else None
if args.model == "zeus":
    from zeus import Zeus, InferenceOptions
    import tensorflow as tf
    metadata["device"] = "tensorflow-auto"
    metadata["tensorflow_gpus"] = [d.name for d in tf.config.list_physical_devices("GPU")]
    model = Zeus.load(Path(args.checkpoint))
    loaded = time.perf_counter()
    text = model.predict([Path(args.image).read_bytes()], InferenceOptions(batch_size=1))[0]
else:
    import torch
    from PIL import Image
    if args.model == "legato":
        from legato.models import LegatoModel
        from transformers import AutoProcessor, GenerationConfig
        checkpoint = args.checkpoint
        if args.revision:
            # Upstream forwards kwargs to the separate vision encoder. Passing
            # the decoder's revision there requests a nonexistent encoder SHA.
            from huggingface_hub import snapshot_download
            try:
                checkpoint = snapshot_download(args.checkpoint, revision=args.revision, local_files_only=True)
            except Exception:
                checkpoint = snapshot_download(args.checkpoint, revision=args.revision)
        model = LegatoModel.from_pretrained(checkpoint).to(args.device).eval()
        processor = AutoProcessor.from_pretrained(checkpoint)
        if args.fp16:
            model = model.half()
        with Image.open(args.image) as image:
            inputs = processor(images=[image.convert("RGB")], truncation=True, return_tensors="pt")
        inputs = {k:v.to(args.device) for k,v in inputs.items()}
        loaded = time.perf_counter()
        with torch.inference_mode():
            tokens = model.generate(**inputs,generation_config=GenerationConfig(max_length=args.max_length,num_beams=args.beams,repetition_penalty=1.1),use_model_defaults=False)
        text = processor.batch_decode(tokens,skip_special_tokens=True)[0]
        metadata["token_count"] = len(tokens[0])
        metadata["hit_length_cap"] = len(tokens[0]) >= args.max_length
        metadata["resolved_revision"] = args.revision or getattr(model.config,"_commit_hash",None)
    else:
        import cv2
        from data_augmentation.data_augmentation import convert_img_to_tensor
        from smt_model import SMTModelForCausalLM
        kwargs = {"revision": args.revision} if args.revision else {}
        model, loading = SMTModelForCausalLM.from_pretrained(args.checkpoint, output_loading_info=True, **kwargs)
        errors = {k:loading.get(k,[]) for k in ("missing_keys","unexpected_keys","mismatched_keys","error_msgs") if loading.get(k)}
        if errors:
            raise ValueError(f"Checkpoint does not fully match model implementation: {errors}")
        model = model.to(args.device).eval()
        metadata["checkpoint_loading"] = "exact_match"
        image = cv2.imread(args.image)
        if image is None:
            raise ValueError("Cannot read image")
        original_height, original_width = image.shape[:2]
        scale = min(model.config.maxw / original_width, model.config.maxh / original_height)
        if not args.upscale:
            scale = min(1.0, scale)
        if scale != 1:
            image = cv2.resize(image, (max(1,int(original_width*scale)),max(1,int(original_height*scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
        policy = "aspect-preserving fit to checkpoint maxw/maxh (up or down)" if args.upscale else "aspect-preserving fit within checkpoint maxw/maxh"
        metadata["preprocessing"] = {"original_size":[original_width,original_height],"effective_size":[image.shape[1],image.shape[0]],"scale":scale,"policy":policy}
        metadata.update(max_length=model.maxlen,beams=1,fp16=False)
        loaded = time.perf_counter()
        with torch.inference_mode():
            tokens, _ = model.predict(convert_img_to_tensor(image).unsqueeze(0).to(args.device), convert_to_str=True)
        text = "".join(tokens).replace("<b>","\n").replace("<s>"," ").replace("<t>","\t")
        metadata["token_count"] = len(tokens)
        metadata["hit_length_cap"] = len(tokens) >= model.maxlen - 1
        metadata["resolved_revision"] = args.revision or getattr(model.config,"_commit_hash",None)
        metadata["decoding_note"] = "Official predict() defaults; beams/max-length arguments do not apply to SMT"
end = time.perf_counter()
Path(args.output).write_text(text,encoding="utf-8")
metadata.update(load_seconds=loaded-start,inference_seconds=end-loaded)
Path(args.output+".metadata.json").write_text(json.dumps(metadata,indent=2))
