from flask import Flask, request, jsonify
import json
import os

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "ucus_log.json")


def veri_oku():
    # takim_id -> [{x:enlem, y:boylam, z:irtifa}, ...]
    if not os.path.exists(DATA_PATH):
        return {}

    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            ham = json.load(f)
    except Exception:
        return {}

    if not isinstance(ham, list):
        return {}

    out = {}
    for paket in ham:
        if not isinstance(paket, dict):
            continue

        konumlar = paket.get("konumBilgileri")
        if not isinstance(konumlar, list):
            continue

        for k in konumlar:
            if not isinstance(k, dict):
                continue
            try:
                takim = str(k.get("takim_numarasi", "")).strip()
                enlem = float(k.get("iha_enlem"))
                boylam = float(k.get("iha_boylam"))
                irtifa = float(k.get("iha_irtifa"))
            except Exception:
                continue

            if not takim:
                continue

            out.setdefault(takim, []).append({"x": enlem, "y": boylam, "z": irtifa})

    return out


@app.route("/ucusYolu", methods=["POST"])
def ucus_yolu():
    data = request.get_json(silent=True) or {}
    takim = str(data.get("takim_numarasi", "")).strip()

    if not takim:
        return jsonify({"status": "error", "message": "takim_numarasi gerekli"}), 400

    veri = veri_oku()
    if takim not in veri:
        return jsonify({"status": "error", "message": "Takım ID bulunamadı."}), 404

    return jsonify({"status": "success", "takim_numarasi": takim, "coordinates": veri[takim]})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
