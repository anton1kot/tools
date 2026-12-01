from __future__ import annotations

import os
import math
import secrets
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import (
    Flask, abort, flash, jsonify, redirect, render_template, request,
    send_from_directory, session, url_for,
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import or_
from dotenv import load_dotenv
from PIL import Image, ImageOps, UnidentifiedImageError

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
CATEGORIES = [
    "Инструменты", "Бытовая техника", "Электроника", "Учёба и творчество",
    "Спорт и отдых", "Для быта", "Другое",
]
PRICE_UNITS = {
    "hour": "за час", "day": "за сутки", "week": "за неделю",
    "month": "за месяц", "once": "за весь срок",
}

app = Flask(__name__, instance_relative_config=True)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-this-secret-key"),
    SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///pososedstvu.sqlite"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    UPLOAD_FOLDER=str(BASE_DIR / "uploads"),
)
Path(app.instance_path).mkdir(parents=True, exist_ok=True)
Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

db = SQLAlchemy(app)


class Dormitory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    university = db.Column(db.String(80), nullable=False, default="МАИ")
    address = db.Column(db.String(220), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    listings = db.relationship("Listing", backref="dormitory", lazy=True)


class Listing(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dormitory_id = db.Column(db.Integer, db.ForeignKey("dormitory.id"), nullable=False, index=True)
    title = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=False)
    owner_name = db.Column(db.String(80), nullable=False)
    contacts = db.Column(db.Text, nullable=False)
    room_number = db.Column(db.String(20), nullable=True)
    price_amount = db.Column(db.Float, nullable=True)
    price_unit = db.Column(db.String(20), nullable=True)
    is_free = db.Column(db.Boolean, nullable=False, default=False)
    deposit_amount = db.Column(db.Float, nullable=True)
    image_filename = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="active", index=True)
    edit_token_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class SupportRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    contact = db.Column(db.String(160), nullable=False)
    topic = db.Column(db.String(80), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    status = db.Column(db.String(20), nullable=False, default="new")


DORMITORIES = [
    ("mai-1", "Общежитие №1", "ул. Дубосековская, д. 9"),
    ("mai-2", "Общежитие №2", "ул. Дубосековская, д. 13"),
    ("mai-3", "Общежитие №3", "ул. Константина Царёва, д. 12, стр. 1"),
    ("mai-4", "Общежитие №4", "Факультетский пер., д. 10"),
    ("mai-5", "Общежитие №5", "ул. Панфилова, д. 20, стр. 1"),
    ("mai-6", "Общежитие №6", "ул. Дубосековская, д. 5"),
    ("mai-7a", "Общежитие №7А", "ул. Вилиса Лациса, д. 18"),
    ("mai-7v", "Общежитие №7В", "ул. Вилиса Лациса, д. 14"),
    ("mai-druzhba", "Общежитие «Дружба»", "ул. Фестивальная, д. 4, корп. 3"),
]


def init_database() -> None:
    db.create_all()
    if Dormitory.query.count() == 0:
        for code, name, address in DORMITORIES:
            db.session.add(Dormitory(code=code, name=name, university="МАИ", address=address))
        db.session.commit()


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload(file_storage) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        raise ValueError("Подойдут изображения JPG, PNG или WEBP.")
    try:
        image = Image.open(file_storage.stream)
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Формат изображения не поддерживается.")
        image.verify()
        file_storage.stream.seek(0)
        image = ImageOps.exif_transpose(Image.open(file_storage.stream)).convert("RGB")
        image.thumbnail((1800, 1800))
    except (UnidentifiedImageError, OSError):
        raise ValueError("Файл не похож на корректное изображение. Выбери другое фото.")
    filename = f"{uuid.uuid4().hex}.webp"
    image.save(Path(app.config["UPLOAD_FOLDER"]) / filename, "WEBP", quality=86, method=6)
    return filename


def get_current_dorm() -> Dormitory | None:
    dorm_id = session.get("dormitory_id")
    return db.session.get(Dormitory, dorm_id) if dorm_id else None


def require_current_dorm() -> Dormitory:
    dorm = get_current_dorm()
    if not dorm:
        abort(400, description="Сначала выберите общежитие.")
    return dorm


def listing_payload(item: Listing) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "category": item.category,
        "description": item.description,
        "owner_name": item.owner_name,
        "contacts": item.contacts,
        "room_number": item.room_number or "",
        "price_amount": item.price_amount,
        "price_unit": item.price_unit,
        "price_unit_label": PRICE_UNITS.get(item.price_unit, ""),
        "is_free": item.is_free,
        "deposit_amount": item.deposit_amount,
        "image_url": url_for("uploaded_file", filename=item.image_filename) if item.image_filename else None,
        "status": item.status,
        "dormitory": f"{item.dormitory.name} · МАИ",
        "created_at": item.created_at.strftime("%d.%m.%Y"),
        "updated_at": item.updated_at.strftime("%d.%m.%Y %H:%M"),
    }


def verify_edit_token(item: Listing, token: str | None) -> bool:
    return bool(token and check_password_hash(item.edit_token_hash, token))


def parse_listing_form(form, files=None, existing: Listing | None = None):
    files = files or request.files
    title = (form.get("title") or "").strip()
    category = (form.get("category") or "").strip()
    description = (form.get("description") or "").strip()
    owner_name = (form.get("owner_name") or "").strip()
    contacts = (form.get("contacts") or "").strip()
    room_number = (form.get("room_number") or "").strip()[:20]
    is_free = form.get("is_free") in ("1", "true", "on", "yes")
    price_unit = (form.get("price_unit") or "day").strip()
    price_amount = None
    deposit_amount = None
    if not title or len(title) > 100:
        raise ValueError("Название должно быть от 1 до 100 символов.")
    if category not in CATEGORIES:
        raise ValueError("Выберите категорию из списка.")
    if not description or len(description) > 1200:
        raise ValueError("Описание должно быть от 1 до 1200 символов.")
    if not owner_name or len(owner_name) > 80:
        raise ValueError("Укажите имя или удобное обращение (до 80 символов).")
    if not contacts or len(contacts) > 500:
        raise ValueError("Укажите контакты (до 500 символов).")
    if not is_free:
        if price_unit not in PRICE_UNITS:
            raise ValueError("Выберите единицу оплаты.")
        try:
            price_amount = float((form.get("price_amount") or "").replace(",", "."))
        except ValueError:
            raise ValueError("Укажите корректную цену.")
        if not math.isfinite(price_amount) or price_amount <= 0 or price_amount > 1_000_000:
            raise ValueError("Цена должна быть больше нуля и не превышать 1 000 000 ₽.")
    raw_deposit = (form.get("deposit_amount") or "").strip().replace(",", ".")
    if raw_deposit:
        try:
            deposit_amount = float(raw_deposit)
        except ValueError:
            raise ValueError("Укажите корректную сумму залога.")
        if not math.isfinite(deposit_amount) or deposit_amount < 0 or deposit_amount > 1_000_000:
            raise ValueError("Проверьте сумму залога.")
    image_filename = None
    uploaded = files.get("photo") if files else None
    if uploaded and uploaded.filename:
        image_filename = save_upload(uploaded)
    if existing is None and image_filename is None:
        raise ValueError("Добавь фотографию вещи — так соседям будет проще понять, что именно они берут.")
    return {
        "title": title, "category": category, "description": description,
        "owner_name": owner_name, "contacts": contacts, "room_number": room_number,
        "is_free": is_free, "price_amount": price_amount,
        "price_unit": None if is_free else price_unit,
        "deposit_amount": deposit_amount,
        "image_filename": image_filename,
    }


@app.context_processor
def inject_globals():
    return {
        "current_dorm": get_current_dorm(),
        "categories": CATEGORIES,
        "price_units": PRICE_UNITS,
        "year": datetime.now().year,
    }


@app.template_filter("money")
def money(value):
    if value is None:
        return ""
    return f"{value:,.0f}".replace(",", " ")


@app.route("/", methods=["GET"])
def index():
    if not get_current_dorm():
        return redirect(url_for("choose_dorm"))
    dorm = require_current_dorm()
    q = (request.args.get("q") or "").strip()
    category = request.args.get("category", "")
    price_filter = request.args.get("price", "")
    sort = request.args.get("sort", "new")
    query = Listing.query.filter_by(dormitory_id=dorm.id, status="active")
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Listing.title.ilike(like), Listing.description.ilike(like), Listing.category.ilike(like)))
    if category in CATEGORIES:
        query = query.filter_by(category=category)
    if price_filter == "free":
        query = query.filter_by(is_free=True)
    elif price_filter == "paid":
        query = query.filter_by(is_free=False)
    if sort == "cheap":
        query = query.order_by(Listing.is_free.desc(), Listing.price_amount.asc().nullsfirst())
    elif sort == "expensive":
        query = query.order_by(Listing.price_amount.desc().nullslast())
    else:
        query = query.order_by(Listing.created_at.desc())
    listings = query.all()
    return render_template("board.html", listings=listings, q=q, selected_category=category,
                           price_filter=price_filter, sort=sort, total=Listing.query.filter_by(dormitory_id=dorm.id, status="active").count())


@app.route("/choose-dorm", methods=["GET", "POST"])
def choose_dorm():
    if request.method == "POST":
        try:
            dorm_id = int(request.form.get("dormitory_id", ""))
        except ValueError:
            dorm_id = 0
        dorm = db.session.get(Dormitory, dorm_id)
        if dorm and dorm.is_active:
            session["dormitory_id"] = dorm.id
            return redirect(url_for("index"))
        flash("Выберите общежитие из списка.", "error")
    dormitories = Dormitory.query.filter_by(is_active=True).order_by(Dormitory.id).all()
    return render_template("choose_dorm.html", dormitories=dormitories)


@app.post("/change-dorm")
def change_dorm():
    session.pop("dormitory_id", None)
    return redirect(url_for("choose_dorm"))


@app.route("/listing/new", methods=["GET", "POST"])
def new_listing():
    if not get_current_dorm():
        return redirect(url_for("choose_dorm"))
    dorm = require_current_dorm()
    if request.method == "POST":
        try:
            data = parse_listing_form(request.form, request.files)
            raw_token = secrets.token_urlsafe(24)
            item = Listing(dormitory_id=dorm.id, edit_token_hash=generate_password_hash(raw_token), **data)
            db.session.add(item)
            db.session.commit()
            session["new_listing_access"] = {"id": item.id, "token": raw_token}
            flash("Объявление опубликовано. Соседи уже могут его увидеть!", "success")
            return redirect(url_for("listing_detail", listing_id=item.id, created=1))
        except ValueError as exc:
            flash(str(exc), "error")
    return render_template("listing_form.html", mode="new", item=None, form_values=request.form if request.method == "POST" else {})


@app.route("/listing/<int:listing_id>")
def listing_detail(listing_id: int):
    if not get_current_dorm():
        return redirect(url_for("choose_dorm"))
    dorm = require_current_dorm()
    item = db.session.get(Listing, listing_id)
    if not item or item.dormitory_id != dorm.id or item.status != "active":
        abort(404)
    created_access = None
    pending = session.get("new_listing_access")
    if request.args.get("created") == "1" and pending and pending.get("id") == item.id:
        created_access = pending
        session.pop("new_listing_access", None)
    return render_template("listing_detail.html", item=item, created_access=created_access)


@app.route("/listing/<int:listing_id>/edit")
def edit_listing(listing_id: int):
    return render_template("listing_form.html", mode="edit", item=None, listing_id=listing_id)


@app.route("/api/my-listings", methods=["POST"])
def api_my_listings():
    payload = request.get_json(silent=True) or {}
    tokens = payload.get("tokens", {})
    if not isinstance(tokens, dict):
        return jsonify({"items": []})
    results = []
    for key, token in list(tokens.items())[:100]:
        try:
            item = db.session.get(Listing, int(key))
        except (ValueError, TypeError):
            continue
        if item and verify_edit_token(item, str(token)):
            data = listing_payload(item)
            data["edit_url"] = url_for("edit_listing", listing_id=item.id)
            results.append(data)
    results.sort(key=lambda x: x["id"], reverse=True)
    return jsonify({"items": results})


@app.route("/api/listing/<int:listing_id>", methods=["GET"])
def api_get_listing(listing_id: int):
    item = db.session.get(Listing, listing_id)
    token = request.headers.get("X-Edit-Token")
    if not item or not verify_edit_token(item, token):
        return jsonify({"error": "Нет доступа к этому объявлению. Проверьте код управления."}), 403
    return jsonify({"item": listing_payload(item)})


@app.route("/api/listing/<int:listing_id>/update", methods=["POST"])
def api_update_listing(listing_id: int):
    item = db.session.get(Listing, listing_id)
    token = request.headers.get("X-Edit-Token")
    if not item or not verify_edit_token(item, token):
        return jsonify({"error": "Не удалось подтвердить право редактирования."}), 403
    try:
        data = parse_listing_form(request.form, request.files, item)
        old_image = item.image_filename
        for key, value in data.items():
            if key == "image_filename" and value is None:
                continue
            setattr(item, key, value)
        item.updated_at = datetime.utcnow()
        db.session.commit()
        if data.get("image_filename") and old_image and old_image != item.image_filename:
            old_path = Path(app.config["UPLOAD_FOLDER"]) / old_image
            if old_path.exists():
                old_path.unlink()
        return jsonify({"ok": True, "message": "Изменения сохранены.", "item": listing_payload(item)})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/listing/<int:listing_id>/delete", methods=["POST"])
def api_delete_listing(listing_id: int):
    item = db.session.get(Listing, listing_id)
    token = request.headers.get("X-Edit-Token")
    if not item or not verify_edit_token(item, token):
        return jsonify({"error": "Нет доступа к удалению этого объявления. Проверьте код управления."}), 403
    image_filename = item.image_filename
    db.session.delete(item)
    db.session.commit()
    if image_filename:
        image_path = Path(app.config["UPLOAD_FOLDER"]) / image_filename
        try:
            image_path.unlink(missing_ok=True)
        except OSError:
            app.logger.warning("Could not remove deleted listing image: %s", image_path)
    return jsonify({"ok": True, "message": "Объявление удалено."})


@app.route("/api/listing/<int:listing_id>/status", methods=["POST"])
def api_listing_status(listing_id: int):
    item = db.session.get(Listing, listing_id)
    payload = request.get_json(silent=True) or {}
    if not item or not verify_edit_token(item, request.headers.get("X-Edit-Token")):
        return jsonify({"error": "Нет доступа к этому объявлению."}), 403
    new_status = payload.get("status")
    if new_status not in {"active", "paused"}:
        return jsonify({"error": "Недопустимый статус."}), 400
    item.status = new_status
    item.updated_at = datetime.utcnow()
    db.session.commit()
    return jsonify({"ok": True, "status": item.status})


@app.route("/my-listings")
def my_listings():
    return render_template("my_listings.html")


@app.route("/contract")
def contract_page():
    return render_template("contract.html")


@app.route("/contract/download")
def contract_download():
    return send_from_directory(BASE_DIR / "contract", "dogovor_arendy_universalny.pdf", as_attachment=True,
                               download_name="Dogovor_arendy_veshchi_PoSosedstvu.pdf")


@app.route("/support", methods=["GET", "POST"])
def support():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        contact = (request.form.get("contact") or "").strip()
        topic = (request.form.get("topic") or "Другое").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not contact or not message:
            flash("Заполни имя, контакт и сообщение — мы не умеем читать мысли (пока).", "error")
        elif len(message) > 2000:
            flash("Сообщение получилось слишком длинным. До 2000 символов, пожалуйста.", "error")
        else:
            db.session.add(SupportRequest(name=name[:80], contact=contact[:160], topic=topic[:80], message=message))
            db.session.commit()
            flash("Сообщение сохранено. Спасибо! Мы обязательно разберёмся.", "success")
            return redirect(url_for("support"))
    return render_template("support.html")


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, title="Не нашли такую вещь", message="Возможно, объявление уже сняли с публикации или ссылка устарела."), 404


@app.errorhandler(413)
def too_large(error):
    return render_template("error.html", code=413, title="Фото слишком тяжёлое", message="Загрузи изображение размером до 5 МБ."), 413


@app.cli.command("seed-demo")
def seed_demo():
    """Добавить безопасные демонстрационные объявления с тестовыми контактами."""
    init_database()
    app.config["DATABASE_INITIALIZED"] = True
    dorm = Dormitory.query.filter_by(code="mai-1").first()
    if not dorm:
        print("Сначала инициализируйте базу данных.")
        return
    if Listing.query.count():
        print("В базе уже есть объявления. Демо-данные не добавлены.")
        return
    examples = [
        ("Шуруповёрт Bosch", "Инструменты", "Подойдёт для сборки мебели и мелкого ремонта. Два аккумулятора, биты в комплекте. Состояние отличное.", "Илья", "@demo_ilya", 250, "day", 500),
        ("Проектор для киновечера", "Электроника", "Можно устроить кино прямо на стене. HDMI и пульт в комплекте, помогу подключить.", "Маша", "@demo_masha", 400, "day", 0),
        ("Отпариватель", "Бытовая техника", "Компактный, быстро нагревается. Спасает перед презентациями и свиданиями.", "Катя", "@demo_katya", 100, "day", 0),
        ("Набор отвёрток", "Инструменты", "Магнитные наконечники, несколько размеров. Вернулись все, кроме одной Phillips? Шучу, все на месте.", "Денис", "@demo_denis", 100, "day", 0),
        ("Гиря 8 кг", "Спорт и отдых", "Для домашних тренировок. Самовывоз из общежития, далеко не унесёшь — проверено.", "Рома", "@demo_roma", 150, "week", 0),
        ("Калькулятор инженерный", "Учёба и творчество", "Рабочий, батарейка свежая. На экзамен не сдаётся в аренду вместе с удачей.", "Аня", "@demo_anya", None, None, 0),
    ]
    for title, cat, desc, owner, contacts, amount, unit, deposit in examples:
        token = secrets.token_urlsafe(24)
        db.session.add(Listing(dormitory_id=dorm.id, title=title, category=cat, description=desc,
                               owner_name=owner, contacts=contacts, price_amount=amount, price_unit=unit,
                               is_free=amount is None, deposit_amount=deposit or None,
                               edit_token_hash=generate_password_hash(token)))
    db.session.commit()
    print("Добавлено 6 демо-объявлений. Контакты тестовые, не настоящие.")


@app.before_request
def ensure_database_initialized():
    if not app.config.get("DATABASE_INITIALIZED"):
        init_database()
        app.config["DATABASE_INITIALIZED"] = True


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
