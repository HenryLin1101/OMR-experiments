import base64
import hashlib
import html
import json
from pathlib import Path


def image_tag(path):
    path = Path(path)
    mime = {".svg":"image/svg+xml", ".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg"}.get(path.suffix.lower())
    if not mime or not path.is_file():
        return "<p>沒有影像</p>"
    encoded = base64.b64encode(path.read_bytes()).decode()
    return f'<button class="score-image" type="button" title="點擊放大譜面"><img loading="lazy" src="data:{mime};base64,{encoded}"></button>'


def pages(paths):
    return "".join(image_tag(p) for p in paths) or "<p>未產生譜面</p>"


def build_report(output, samples, results):
    output = Path(output)
    by_id = {r["id"]: r for r in samples}
    # Mapping is a separate file, never embedded in the blind review page.
    ordered = sorted(results, key=lambda r: hashlib.sha256((output.name+r["id"]+r["model"]).encode()).hexdigest())
    mapping, cards, export_rows = [], [], []
    for i, result in enumerate(ordered, 1):
        blind_id = f"case-{i:04}"
        mapping.append({"blind_id":blind_id, "sample_id":result["id"], "model":result["model"]})
        row = by_id[result["id"]]
        reference = json.loads((output/"references"/row["id"]/"result.json").read_text())
        selectors = ""
        for field, title in [("content","音高／節奏"),("structure","聲部／譜表／小節"),("notation","符槓／連線／力度"),("text","歌詞／和弦／文字")]:
            selectors += f'<label>{title}<select data-field="{field}"><option value="">尚未評</option><option value="NA">不適用</option><option value="0">0 無錯誤</option><option value="1">1 少量局部錯誤</option><option value="2">2 多處錯誤</option><option value="3">3 嚴重／不可用</option></select></label>'
        failure = html.escape(" / ".join(f"{k}: {result[k]}" for k in ("inference_status","conversion_status","render_status")))
        cards.append(f'''<article data-case="{blind_id}"><h2>{blind_id} · {html.escape(row['texture'])} / {html.escape(row['condition'])} / {html.escape(row['scope'])}</h2>
        <div class="grid"><section><h3>原始輸入</h3>{image_tag(reference['image'])}</section><section><h3>正確標註</h3>{pages(reference.get('renders',[]))}</section><section><h3>辨識後譜面</h3>{pages(result.get('renders',[]))}</section><section><h3>正確原生標註經轉換</h3>{pages(result.get('roundtrip_renders',[]))}</section></div>
        <p>{failure}</p><div class="ratings">{selectors}<label>修正時間（秒）<input type="number" min="0" data-field="correction_seconds"></label><label>修正操作次數<input type="number" min="0" data-field="operations"></label></div><textarea data-field="notes" placeholder="具體錯誤與判斷依據"></textarea></article>''')
        export_rows.append({"blind_id":blind_id})
    write = lambda p,v: p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding="utf-8")
    write(output/"blind-map.json", mapping)
    state_key = "omrbench:" + hashlib.sha256((output/"results.json").read_bytes()).hexdigest()
    script = '''
const zoom=document.querySelector('#zoom');
document.querySelectorAll('.score-image').forEach(button=>button.addEventListener('click',()=>{zoom.querySelector('img').src=button.querySelector('img').src;zoom.showModal()}));
zoom.querySelector('button').addEventListener('click',()=>zoom.close());
const stateKey=STATE_KEY, cases=CASES;
let saved={}; try {saved=JSON.parse(localStorage.getItem(stateKey)||'{}')}catch(e){}
const reviewer=document.querySelector('#reviewer'); reviewer.value=saved.reviewer||'';
function persist(){saved.reviewer=reviewer.value; document.querySelectorAll('article').forEach(card=>{const values={};card.querySelectorAll('[data-field]').forEach(input=>values[input.dataset.field]=input.value);saved[card.dataset.case]=values;});try{localStorage.setItem(stateKey,JSON.stringify(saved))}catch(e){document.querySelector('#notice').textContent='瀏覽器無法保存，請立即匯出 CSV';}}
document.querySelectorAll('article').forEach(card=>card.querySelectorAll('[data-field]').forEach(input=>{input.value=(saved[card.dataset.case]||{})[input.dataset.field]||'';input.addEventListener('change',persist)})); reviewer.addEventListener('change',persist);
document.querySelector('#export').addEventListener('click',()=>{persist();const fields=['blind_id','reviewer','content','structure','notation','text','correction_seconds','operations','notes'];const quote=v=>{let s=String(v??'');if(/^[=+@-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};const lines=[fields.map(quote).join(',')];cases.forEach(row=>{const values={...row,...saved[row.blind_id],reviewer:reviewer.value};lines.push(fields.map(f=>quote(values[f])).join(','))});const url=URL.createObjectURL(new Blob(['\\ufeff'+lines.join('\\r\\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='reviews.csv';a.click();URL.revokeObjectURL(url)});
'''.replace("STATE_KEY",json.dumps(state_key)).replace("CASES",json.dumps(export_rows))
    document = '''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OMR 盲測檢查</title><style>
body{font:16px system-ui;background:#f3f5f8;color:#182536;margin:0;padding:24px}header{position:sticky;top:0;background:#fff;padding:16px;border-radius:12px;z-index:1}article{background:white;padding:20px;margin:24px 0;border-radius:12px}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}section{overflow:auto;border:1px solid #ccd5df;padding:8px}img{width:100%;height:auto}.score-image{border:0;background:white;padding:0;width:100%;cursor:zoom-in}dialog{width:90vw;max-width:1600px;max-height:90vh;overflow:auto;border:0;border-radius:12px}dialog::backdrop{background:#0009}dialog button{position:sticky;top:0}h2{font-size:20px}h3{font-size:16px}.ratings{display:flex;gap:16px;flex-wrap:wrap}label{display:grid;gap:5px}select,input,textarea,button{font:inherit;padding:8px}textarea{width:95%;height:70px;margin-top:12px}button{cursor:pointer}@media(max-width:1000px){.grid{grid-template-columns:1fr 1fr}}@media(max-width:600px){.grid{grid-template-columns:1fr}}</style>
<header><h1>OMR 人工盲測</h1><p>依資訊正確性判斷；重新排版的間距、字型、換行不算錯誤。無法渲染仍需記錄。模型對照與自動分數另存，請先獨立評分。</p><label>評分者<input id="reviewer" placeholder="例如 R1"></label><button id="export">匯出人工評分 CSV</button><span id="notice">評分暫存於本機瀏覽器；完成後請匯出。</span></header>'''+"".join(cards)+'<dialog id="zoom"><button type="button">關閉放大譜面</button><img alt="放大樂譜"></dialog><script>'+script+"</script></html>"
    (output/"review.html").write_text(document,encoding="utf-8")
