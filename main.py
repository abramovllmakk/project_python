import json
import os
import socket
from datetime import date
from pathlib import Path

save_file = Path(__file__).with_name("data.json")
with open(save_file, encoding="utf-8") as file:
    data = json.load(file)

photos = data.setdefault("photos", {})
users = data["users"]
cars = data["cars"]
offers = data["offers"]
wishes = data["wishes"]
regions = []
for user in users:
    if user["region"] not in regions:
        regions.append(user["region"])


def car_of(user_id):
    for car in cars:
        if car["owner_id"] == user_id:
            return car
    raise ValueError


def owner(user_id):
    for user in users:
        if user["id"] == user_id:
            return user
    raise ValueError


choices = {
    "gearbox": ["Механика", "Автомат", "Вариатор", "Робот", "Редуктор"],
    "drive": ["Передний", "Задний", "Полный"],
    "engine": ["Бензин", "Дизель", "Гибрид", "Электро", "Газ"],
    "body": ["Седан", "Хэтчбек", "Лифтбек", "Универсал", "Кроссовер",
             "Внедорожник", "Купе", "Минивэн", "Пикап", "Другое"]
}


def read_specs(form):
    specs = {}
    for key in choices:
        if form[key] not in choices[key]:
            raise ValueError
        specs[key] = form[key]

    power = int(form["power"])
    if not 1 <= power <= 5000:
        raise ValueError
    specs["power"] = power

    if specs["engine"] == "Электро":
        specs["volume"] = 0
    else:
        volume = float(form["volume"].replace(",", "."))
        if not 0 < volume <= 20:
            raise ValueError
        specs["volume"] = volume
    return specs


def add_car(form):
    user_id = len(users) + 1
    region = form["region"]
    year = int(form["year"])
    price = int(form["price"])
    km = int(form["km"])
    if region not in regions or not 1886 <= year <= date.today().year:
        raise ValueError
    if not 1 <= price <= 999999999 or not 0 <= km <= 9999999:
        raise ValueError

    name = check_text(form["name"], 40)
    brand = check_text(form["brand"], 40)
    model = check_text(form["model"], 40)
    if not name or not brand or not model:
        raise ValueError

    user = {"id": user_id, "name": name, "region": region}
    car = {"id": len(cars) + 1, "owner_id": user_id, "brand": brand, "model": model,
           "year": year, "probeg_km": km, "price_car": price}
    car.update(read_specs(form))
    users.append(user)
    cars.append(car)
    return user_id


def busy(user_id):
    for offer in offers:
        if user_id in (offer["sender"], offer["receiver"]) and offer["status"] == "Принято":
            return True
    return False


def available(first, second):
    if first == second or owner(first)["region"] != owner(second)["region"]:
        return False
    if busy(first) or busy(second):
        return False
    for offer in offers:
        pair = [offer["sender"], offer["receiver"]]
        if first in pair and second in pair and offer["status"] == "На рассмотрении":
            return False
    return True


def send_offer(form):
    sender = int(form["sender"])
    receiver = int(form["receiver"])
    amount = int(form["amount"])
    if not available(sender, receiver) or not 0 <= amount <= 999999999:
        raise ValueError
    payer = int(form["payer"])
    if payer not in (sender, receiver):
        raise ValueError
    offers.append({"sender": sender, "receiver": receiver, "payer": payer,
                   "amount": amount, "status": "На рассмотрении"})
    return sender


def answer(form):
    number = int(form["number"])
    if not 0 <= number < len(offers):
        raise ValueError
    offer = offers[number]
    receiver = int(form["receiver"])
    if receiver != offer["receiver"] or offer["status"] != "На рассмотрении":
        raise ValueError
    if form["answer"] == "yes":
        offer["status"] = "Принято"
        pair = [offer["sender"], receiver]
        for other in offers:
            if other["status"] != "На рассмотрении":
                continue
            if other["sender"] in pair or other["receiver"] in pair:
                other["status"] = "Закрыто"
    elif form["answer"] == "no":
        offer["status"] = "Отклонено"
    else:
        raise ValueError
    return receiver


def image_type(image):
    if image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"):
        return "image/jpeg"
    if image.startswith(b"\x89PNG\r\n\x1a\n") and image.endswith(b"IEND\xaeB\x60\x82"):
        return "image/png"
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    raise ValueError


def submit(path, form):
    if path == "/add":
        user_id = add_car(form)
        if form.get("photo"):
            photos[str(user_id)] = {"image": form["photo"].hex()}
    elif path == "/photo":
        user_id = int(form["user"])
        car_of(user_id)
        photos[str(user_id)] = {"image": form["photo"].hex()}
    elif path == "/specs":
        user_id = int(form["user"])
        car = car_of(user_id)
        car.update(read_specs(form))
        car.pop("example", None)
    elif path == "/wishes":
        user_id = int(form["user"])
        owner(user_id)
        wishes[str(user_id)] = read_wishes(form)
    elif path == "/send":
        user_id = send_offer(form)
    elif path == "/answer":
        user_id = answer(form)
    else:
        raise ValueError
    with open(save_file, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    if path in ("/add", "/wishes"):
        return f"/cars/{user_id}"
    return f"/{user_id}"


def check_text(text, limit):
    if len(text) > limit:
        raise ValueError
    for char in '<>&"':
        if char in text:
            raise ValueError
    return text


def check_car(wishes, my_car, other_car):
    if not wishes:
        return []
    brands, year, budget = wishes
    reasons = []
    allowed = []
    for brand in brands.split(","):
        if brand.strip():
            allowed.append(brand.strip().lower())

    if allowed and other_car["brand"].lower() not in allowed:
        reasons.append("нужна другая марка")
    if other_car["year"] < year:
        reasons.append(f"нужен автомобиль от {year} года")

    extra = other_car["price_car"] - my_car["price_car"]
    if budget is not None and extra > budget:
        reasons.append("не хватает " + money(extra - budget) + " на доплату")
    return reasons


def money(value):
    return f"{value:,}".replace(",", " ") + " ₽"


def wishes_form(user_id, wishes):
    if not wishes:
        wishes = ["", 0, None]
    brands, year, budget = wishes
    if budget is None:
        budget = ""
    return f"""<form class="search" method="post" action="/wishes">
    <input type="hidden" name="user" value="{user_id}">
    <div>
      <label>Марки через запятую
        <input name="brands" maxlength="80" placeholder="Любые" value="{brands}">
      </label>
      <label>Год выпуска от
        <input type="number" name="since" min="1886" max="2100" value="{year or ''}" placeholder="Любой">
      </label>
      <label>Моя максимальная доплата, ₽
        <input type="number" name="budget" min="0" max="999999999" value="{budget}" placeholder="Без ограничения">
      </label>
    </div>
    <button>Сохранить и подобрать</button></form>"""


def read_wishes(form):
    brands = check_text(form["brands"], 80)
    year = int(form["since"] or 0)
    if year and not 1886 <= year <= 2100:
        raise ValueError
    budget = None
    if form["budget"]:
        budget = int(form["budget"])
        if not 0 <= budget <= 999999999:
            raise ValueError
    return [brands, year, budget]


cities = {
    "Москва": "Москва",
    "Свердловская область": "Екатеринбург",
    "Республика Татарстан": "Казань",
    "Республика Башкортостан": "Уфа"
}


def encode_query(text):
    result = ""
    for byte in text.encode("utf-8"):
        result += f"%{byte:02X}"
    return result


def map_html(query):
    encoded = encode_query(query)
    link = "https://yandex.ru/maps/?text=" + encoded
    html = f'<p><a href="{link}" target="_blank" rel="noopener">Открыть в Яндекс Картах</a></p>'
    key = os.getenv("YANDEX_MAPS_KEY", "")
    if not key:
        url = "https://yandex.ru/map-widget/v1/?text=" + encoded
        return html + f'<iframe title="Результаты на карте" src="{url}"></iframe>'

    return html + map_template.replace("API_KEY", key)


def get_city(form, region):
    city = form.get("city", cities[region])
    if not city:
        raise ValueError
    return check_text(city, 60)


def service_page(car, region, form, me):
    city = get_city(form, region)
    repair = form.get("repair", "диагностика перед покупкой")
    if not repair:
        raise ValueError
    check_text(repair, 100)
    model = car["brand"] + " " + car["model"]
    query = f"{city}, автосервис {model}, {repair}"
    user_id = car["owner_id"]
    return f"""
    <a href="/{user_id}">Профиль владельца</a>
    <h1>Автосервисы для {model} · {car['year']}</h1>
    <form class="search" method="get" action="/service/{user_id}">
      <input type="hidden" name="me" value="{me}">
      <div>
        <label>Город или район<input name="city" value="{city}" maxlength="60" required></label>
        <label>Что нужно починить<input name="repair" value="{repair}" maxlength="100" required></label>
      </div>
      <button>Найти на карте</button>
    </form>
    <p id="query">{query}</p>
    {map_html(query)}
    <p>Если результатов мало, попробуйте «замена масла» или «диагностика».
    Уточните у сервиса, работает ли он с вашей моделью.</p>"""


def car_name(car):
    return f"{car['brand']} {car['model']} {car['year']}"


def parts_page(user, form):
    me = user["id"]
    selected = int(form.get("car", me))
    city = get_city(form, user["region"])
    part = check_text(form.get("part", ""), 100)
    model = car_name(car_of(selected))
    options = ""
    for car in cars:
        number = car["owner_id"]
        mark = "selected" if number == selected else ""
        options += f'<option value="{number}" {mark}>{car_name(car)}</option>'

    html = f"""<h1>Поиск запчастей</h1>
    <form class="search" action="/parts/{me}" method="get">
      <div>
        <label>Машина<select name="car">{options}</select></label>
        <label>Город<input name="city" value="{city}" maxlength="60" required></label>
      </div>
      <label>Название или артикул детали
        <input name="part" value="{part}" maxlength="100" placeholder="Например, масляный фильтр" required>
      </label>
      <button>Найти запчасть</button>
    </form>"""
    if part:
        query = f"{city}, автозапчасти {model}, {part}"
        html += f"""<h3>Магазины на карте</h3>
        <p id="query">{query}</p>"""
        html += map_html(query)
    return html


def specs_form(car):
    labels = {"gearbox": "Коробка передач", "drive": "Привод",
              "engine": "Тип двигателя", "body": "Кузов"}
    html = "<div>"
    for key in choices:
        html += f'<label>{labels[key]}<select name="{key}" required>'
        html += '<option value="">Выберите</option>'
        for value in choices[key]:
            selected = "selected" if car.get(key) == value else ""
            html += f'<option {selected}>{value}</option>'
        html += "</select></label>"

    return html + f"""
      <label>Объём мотора, л
        <input name="volume" inputmode="decimal" placeholder="Например, 1,6" value="{car.get('volume', '')}">
      </label>
      <label>Мощность, л. с.
        <input name="power" type="number" min="1" max="5000" value="{car.get('power', '')}" required>
      </label>
    </div><p>Для электромобиля объём можно оставить пустым.</p>"""


def specs_info(car):
    if "engine" not in car:
        return ""
    engine = car["engine"]
    if car["volume"]:
        engine += " " + str(car["volume"]).replace(".", ",") + " л"
    html = f"""<dl>
      <dt>Кузов</dt><dd>{car['body']}</dd>
      <dt>Двигатель</dt><dd>{engine}</dd>
      <dt>Мощность</dt><dd>{car['power']} л. с.</dd>
      <dt>Коробка передач</dt><dd>{car['gearbox']}</dd>
      <dt>Привод</dt><dd>{car['drive']}</dd>
    </dl>"""
    if car.get("example"):
        html += "<small>Пример комплектации</small><br>"
    return html


def car_photo(user_id):
    photo = photos.get(str(user_id))
    if not photo:
        return ""
    link = f"/image/{user_id}"
    html = f'<figure><a href="{link}" target="_blank"><img src="{link}" alt="Фото автомобиля"></a>'
    if "source" in photo:
        html += f"""<figcaption>Пример модели · {photo['author']} ·
        <a href="{photo['source']}" target="_blank">Wikimedia Commons</a> ·
        <a href="{photo['url']}" target="_blank">{photo['license']}</a></figcaption>"""
    return html + "</figure>"


def description(user_id, me):
    car = car_of(user_id)
    km = f"{car['probeg_km']:,}".replace(",", " ")
    return f"""<h2>{car['brand']} {car['model']}</h2>
    {car_photo(user_id)}
    <p>{car['year']} г. · {km} км</p>{specs_info(car)}<strong>{money(car['price_car'])}</strong>
    <a class="service" href="/service/{user_id}?me={me}">Автосервисы на карте</a>"""


def wanted_car(preferences):
    brands, year, budget = preferences
    text = brands or "любая марка"
    if year:
        text += f", от {year} г."
    if budget is not None:
        text += ", доплата до " + money(budget)
    return f"<p>Ищет — {text}</p>"


def catalog(me):
    if busy(me):
        return '<h1>Машины на обмен</h1><article>Обмен уже согласован. Подробности есть в профиле.</article>'

    mine = wishes.get(str(me))
    my_car = car_of(me)
    html = "<h1>Машины на обмен</h1>"
    html += f"<p>{owner(me)['region']}. Сначала показываем взаимные совпадения.</p>"
    html += wishes_form(me, mine)
    matches = []
    suitable = []
    others = []
    for user in users:
        other = user["id"]
        if not available(me, other):
            continue
        theirs = wishes.get(str(other))
        car = car_of(other)
        my_reasons = check_car(mine, my_car, car)
        their_reasons = check_car(theirs, car, my_car)

        if theirs:
            info = wanted_car(theirs)
        else:
            info = "<p>Владелец ещё не указал пожелания.</p>"
        if my_reasons:
            info += "<p>Вам не подходит — " + ", ".join(my_reasons) + ".</p>"
        if their_reasons:
            info += "<p>Владельцу не подходит — " + ", ".join(their_reasons) + ".</p>"

        if my_reasons:
            others.append(catalog_card(me, other, info))
        elif not mine or not theirs or their_reasons:
            suitable.append(catalog_card(me, other, info))
        else:
            matches.append(catalog_card(me, other, info, True))

    if not mine:
        html += "<p>Сохраните пожелания, чтобы видеть взаимные совпадения.</p>"
    count = len(matches) + len(suitable)
    html += f"<h3>Подходят по вашим условиям ({count})</h3>"
    if count:
        html += "".join(matches)
        html += "".join(suitable)
    elif others:
        html += "<p>Попробуйте изменить марку, год выпуска или доплату.</p>"
    else:
        html += "<p>Других доступных машин в регионе пока нет.</p>"
    if others:
        html += f"<details><summary>Не подходят по вашим условиям ({len(others)})</summary>"
        html += "".join(others) + "</details>"
    return html


def catalog_card(me, other, info, match=False):
    diff = car_of(other)["price_car"] - car_of(me)["price_car"]
    first, second = me, other
    if diff < 0:
        first, second = other, me
    style = "other"
    if match:
        style = "match"
        info = "<p><small>Взаимное совпадение</small></p>" + info
    return f"""<article class="{style}">
    <div><small>Владелец · {owner(other)['name']}</small>
    {description(other, me)}
    {info}</div>
    <form method="post" action="/send">
      <input type="hidden" name="sender" value="{me}">
      <input type="hidden" name="receiver" value="{other}">
      <label>Кто доплачивает
        <select name="payer">
          <option value="{first}">{owner(first)['name']}</option>
          <option value="{second}">{owner(second)['name']}</option>
        </select>
      </label>
      <label>Доплата, ₽
        <input type="number" name="amount" min="0" max="999999999" value="{abs(diff)}" required>
      </label>
      <button>Предложить обмен</button>
    </form></article>"""


def notifications(me):
    html = ""
    for i, offer in enumerate(offers):
        incoming = offer["receiver"] == me
        if incoming:
            other = offer["sender"]
            title = "Входящее от"
        elif offer["sender"] == me:
            other = offer["receiver"]
            title = "Отправлено владельцу ·"
        else:
            continue
        terms = "Без доплаты"
        if offer["amount"] > 0:
            terms = owner(offer["payer"])["name"] + " доплачивает " + money(offer["amount"])
        card = f"""<article><small>{title} {owner(other)['name']} · {offer['status']}</small>
        {description(other, me)}<p>{terms}</p>"""
        if incoming and offer["status"] == "На рассмотрении":
            card += f"""<form method="post" action="/answer">
            <input type="hidden" name="number" value="{i}">
            <input type="hidden" name="receiver" value="{me}">
            <button name="answer" value="yes">Принять</button>
            <button class="light" name="answer" value="no">Отклонить</button></form>"""
        card += f'<a href="/{other}">Открыть профиль · {owner(other)["name"]}</a></article>'
        html = card + html
    return html


def profile(me):
    user = owner(me)
    html = f"""<h1>Профиль</h1>
    <section>
      <small>{user['name']} · {user['region']}</small>
      {description(me, me)}
      <details>
        <summary>Загрузить или заменить фото</summary>
        <form action="/photo" method="post" enctype="multipart/form-data">
          <input type="hidden" name="user" value="{me}">
          <label>JPEG, PNG или WebP до 5 МБ
            <input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required>
          </label>
          <button>Сохранить фото</button>
        </form>
      </details>
      <details>
        <summary>Изменить характеристики</summary>
        <form action="/specs" method="post">
          <input type="hidden" name="user" value="{me}">
          {specs_form(car_of(me))}
          <button>Сохранить характеристики</button>
        </form>
      </details>
    </section>
    <a href="/new/{me}">Добавить автомобиль нового участника</a>
    <h3>Предложения об обмене</h3>"""
    messages = notifications(me)
    if messages:
        html += messages
    else:
        html += f'<p>Предложений пока нет. <a href="/cars/{me}">Посмотреть машины</a></p>'
    return html


def sidebar(me, current):
    links = {
        "profile": "Профиль",
        "cars": "Машины на обмен",
        "parts": "Поиск запчастей"
    }
    html = '<aside><b>Размен</b><nav>'
    for name in links:
        style = "active" if name == current else ""
        html += f'<a class="{style}" href="/{name}/{me}">{links[name]}</a>'
    html += f"""</nav><details>
    <summary>{owner(me)['name']}<br><small>Сменить участника</small></summary>"""
    for user in users:
        html += f"""<a href="/{user['id']}">{user['name']} · {user['region']}</a>"""
    return html + "</details></aside>"


def new_car_form():
    options = ""
    for region in regions:
        options += f"<option>{region}</option>"
    html = new_form.replace("SPECS", specs_form({}))
    html = html.replace("REGIONS", options)
    return html.replace("YEAR", str(date.today().year))


def page(path, form=None):
    if form is None:
        form = {}

    if path == "/":
        path = "/profile/7"
    elif path == "/new":
        path = "/new/7"
    elif path[1:].isdigit():
        path = "/profile" + path

    current, number = path[1:].split("/")
    me = int(number)
    if current == "profile":
        content = profile(me)
    elif current == "cars":
        content = catalog(me)
    elif current == "parts":
        content = parts_page(owner(me), form)
    elif current == "new":
        content = new_car_form()
        current = "profile"
    elif current == "service":
        me = int(form.get("me", number))
        car = car_of(int(number))
        content = service_page(car, owner(me)["region"], form, me)
        current = "profile" if me == int(number) else "cars"
    else:
        raise ValueError

    return f"""<!doctype html>
    <html lang="ru">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Размен</title>
      <link rel="icon" href="data:,">
      <style>{css}</style>
    </head>
    <body>
      {sidebar(me, current)}
      <main>{content}</main>
    </body>
    </html>"""


def decode_value(value):
    parts = value.replace("+", " ").split("%")
    result = parts[0].encode()
    for part in parts[1:]:
        result += bytes.fromhex(part[:2]) + part[2:].encode()
    return result.decode("utf-8")


def read_upload(body):
    boundary = body.split(b"\r\n", 1)[0]
    form = {}
    for part in body.split(boundary)[1:-1]:
        headers, value = part.split(b"\r\n\r\n", 1)
        name = headers.split(b'name="')[1].split(b'"')[0].decode()
        value = value[:-2]
        if name == "photo":
            if value:
                if len(value) > 5 * 1024 * 1024:
                    raise ValueError
                image_type(value)
                form[name] = value
        else:
            form[name] = value.decode().strip()
    return form


def read_request(client):
    with client.makefile("rb") as request:
        method, path, version = request.readline(8192).decode().split()
        size = 0
        upload = False
        for line in request:
            if line == b"\r\n":
                break
            if line.lower().startswith(b"content-type: multipart/form-data"):
                upload = True
            if line.lower().startswith(b"content-length:"):
                size = int(line.split(b":")[1])

        if upload and path in ("/add", "/photo"):
            if not 0 < size <= 5 * 1024 * 1024 + 16000:
                raise ValueError
            return method, path, read_upload(request.read(size))
        if not 0 <= size <= 10000:
            raise ValueError
        fields = request.read(size).decode()

    if method == "GET":
        path, separator, fields = path.partition("?")

    form = {}
    if fields:
        for field in fields.split("&"):
            key, value = field.split("=", 1)
            form[key] = decode_value(value).strip()
    if path == "/photo" or "photo" in form:
        raise ValueError
    return method, path, form


def respond(client, status, html, extra=""):
    body = html.encode("utf-8")
    headers = f"HTTP/1.1 {status}\r\n"
    headers += "Content-Type: text/html; charset=utf-8\r\n"
    headers += f"Content-Length: {len(body)}\r\n"
    headers += extra + "Connection: close\r\n\r\n"
    client.sendall(headers.encode() + body)


def handle(client):
    method, path, form = read_request(client)
    if method == "GET" and path.startswith("/image/"):
        photo = photos[path.split("/")[2]]
        image = bytes.fromhex(photo["image"])
        headers = f"HTTP/1.1 200 OK\r\nContent-Type: {image_type(image)}\r\n"
        headers += "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
        headers += f"Content-Length: {len(image)}\r\nConnection: close\r\n\r\n"
        client.sendall(headers.encode() + image)
    elif method == "GET":
        respond(client, "200 OK", page(path, form))
    elif method == "POST":
        address = submit(path, form)
        respond(client, "303 See Other", "", f"Location: {address}\r\n")
    else:
        respond(client, "405 Method Not Allowed", "Метод не поддерживается")


#вот то что ниже чуток помогла нейронка,не особо за фронт шарю

new_form = """<h1>Добавить автомобиль</h1>
<p>Создайте участника для демонстрации обмена.</p>
<article>
  <form method="post" action="/add" enctype="multipart/form-data">
    <label>Фото автомобиля (JPEG, PNG или WebP до 5 МБ)
      <input type="file" name="photo" accept="image/jpeg,image/png,image/webp">
    </label>
    <div>
      <label>Ваше имя<input name="name" maxlength="40" placeholder="Иван" required></label>
      <label>Регион<select name="region">REGIONS</select></label>
      <label>Марка<input name="brand" maxlength="40" placeholder="Ford" required></label>
      <label>Модель<input name="model" maxlength="40" placeholder="Focus" required></label>
      <label>Год выпуска<input name="year" type="number" min="1886" max="YEAR" required></label>
      <label>Пробег, км<input name="km" type="number" min="0" max="9999999" required></label>
      <label>Цена, ₽<input name="price" type="number" min="1" max="999999999" required></label>
    </div>
    <h3>Характеристики</h3>
    SPECS
    <button>Показать варианты обмена</button>
  </form>
</article>
"""


map_template = """<div id="map"></div>
<script src="https://api-maps.yandex.ru/2.1/?apikey=API_KEY&amp;lang=ru_RU"></script>
<script>
ymaps.ready(function () {
    const map = new ymaps.Map("map", {
        center: [55.75, 37.62], zoom: 5, controls: ["searchControl", "zoomControl"]
    }, {searchControlProvider: "yandex#search"});
    map.controls.get("searchControl").search(document.getElementById("query").textContent);
});
</script>
"""


css = Path(__file__).with_name("style.css").read_text(encoding="utf-8")


if __name__ == "__main__":
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", 8080))
        server.listen()
        print("Откройте http://127.0.0.1:8080")
        while True:
            client, address = server.accept()
            with client:
                client.settimeout(3)
                try:
                    handle(client)
                except (ValueError, KeyError, IndexError):
                    respond(client, "400 Bad Request",
                            'Проверьте данные. Для фото подходят JPEG, PNG и WebP до 5 МБ. <a href="/">На главную</a>')
                except OSError:
                    continue
