"""Đánh giá chéo nhóm 4 - ẩn danh hoàn toàn.
- Không có tên người chấm. Mỗi trình duyệt có một mã ngẫu nhiên (token).
- Máy chủ chỉ lưu MÃ BĂM của token để chặn nộp trùng.
- Chỉ lưu tổng điểm và số lượt cho từng thành viên (không lưu từng bản ghi).
Chạy: pip install flask && python server.py
"""
import json, os, hashlib, threading
from flask import Flask, request, jsonify, send_from_directory, Response

MEMBERS = ["Phan Việt Hà", "Trần Ngọc Khánh", "Nguyễn Thanh Huyền", "Phạm Nguyệt Ánh",
           "Văn Gia Linh", "Nguyễn Quỳnh Chi", "Nguyễn Ngọc Anh"]
BASE = os.path.dirname(os.path.abspath(__file__))
RATINGS = os.path.join(BASE, "ratings.json")
SUBMITTED = os.path.join(BASE, "submitted.json")
ADMIN_KEY = os.environ.get("ADMIN_KEY", "doi-mat-khau-nay")
SALT = os.environ.get("SALT", "nhom4-salt-doi-cai-nay")
lock = threading.Lock()
app = Flask(__name__)

def read(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def hash_token(tok):
    return hashlib.sha256((SALT + str(tok)).encode("utf-8")).hexdigest()

def fresh_agg():
    return {m: {"sum": 0.0, "count": 0} for m in MEMBERS}

def compute_totals():
    agg = read(RATINGS, fresh_agg())
    return {m: {"avg": round(agg[m]["sum"] / agg[m]["count"], 1) if agg[m]["count"] else 0,
                "count": agg[m]["count"]} for m in MEMBERS}

@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp

@app.route("/")
def index():
    return send_from_directory(BASE, "index.html")

@app.route("/api/members")
def members():
    return jsonify(MEMBERS)

@app.route("/api/status")
def status():
    return jsonify(submitted=hash_token(request.args.get("token", "")) in read(SUBMITTED, []))

@app.route("/api/submit", methods=["POST", "OPTIONS"])
def submit():
    if request.method == "OPTIONS":
        return ("", 204)
    body = request.get_json(force=True, silent=True) or {}
    tok = body.get("token", "")
    scores = body.get("scores", {})
    if not isinstance(tok, str) or len(tok) < 16:
        return jsonify(error="Thiếu mã trình duyệt"), 400
    if set(scores.keys()) != set(MEMBERS):
        return jsonify(error="Phải chấm đủ 7 thành viên"), 400
    for v in scores.values():
        if not isinstance(v, (int, float)) or not (0 <= v <= 100):
            return jsonify(error="Điểm phải nằm trong 0–100"), 400
    h = hash_token(tok)
    with lock:
        subs = read(SUBMITTED, [])
        if h in subs:
            return jsonify(error="Bạn đã nộp rồi"), 409
        subs.append(h)
        write(SUBMITTED, subs)
        agg = read(RATINGS, fresh_agg())
        for m, v in scores.items():
            agg[m]["sum"] += float(v)
            agg[m]["count"] += 1
        write(RATINGS, agg)
    return jsonify(ok=True)

@app.route("/api/totals")
def totals():
    if hash_token(request.args.get("token", "")) not in read(SUBMITTED, []):
        return jsonify(error="Bạn cần nộp đánh giá trước"), 403
    return jsonify(compute_totals())

def key_ok():
    return request.args.get("key") == ADMIN_KEY

@app.route("/admin")
def admin():
    if not key_ok():
        return Response("Sai mật khẩu", status=403)
    t = compute_totals()
    n_sub = len(read(SUBMITTED, []))
    rows = "".join(f"<tr><th>{m}</th><td><b>{v['avg']}</b></td><td>{v['count']}</td></tr>" for m, v in t.items())
    html = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"><title>Kết quả</title>
<style>body{{font-family:system-ui,sans-serif;padding:24px;background:#f5f7fb}}
table{{border-collapse:collapse;background:#fff;font-size:15px}}th,td{{border:1px solid #e5e9f2;padding:10px 14px;text-align:center}}th{{background:#eef2ff}}</style>
</head><body><h2>Tổng đánh giá hiện tại (ẩn danh)</h2><p>Số người đã nộp: <b>{n_sub}</b></p>
<table><tr><th>Thành viên</th><th>Điểm TB (%)</th><th>Số lượt chấm</th></tr>{rows}</table>
<p>Tải dữ liệu tổng hợp: <a href="/api/raw?key={request.args.get('key')}">ratings.json</a></p></body></html>"""
    return Response(html, mimetype="text/html")

@app.route("/api/raw")
def raw():
    if not key_ok():
        return Response("Sai mật khẩu", status=403)
    return jsonify(read(RATINGS, fresh_agg()))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
