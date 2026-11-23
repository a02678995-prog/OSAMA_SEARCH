from flask import Flask, render_template_string, request, redirect
import requests
import sqlite3
from urllib.parse import quote_plus

import os

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
def init_db():
    conn = sqlite3.connect("osama.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            description TEXT,
            url TEXT UNIQUE
        )
    """)
    conn.commit()
    conn.close()

init_db()

PAGE = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OSAMA SEARCH</title>
<style>
body {
    margin: 0;
    padding: 30px 16px;
    font-family: Arial, sans-serif;
    background: #101827;
    color: white;
    text-align: center;
}
h1 { color: #55c8ff; font-size: 32px; }
input {
    width: 90%;
    max-width: 450px;
    padding: 15px;
    border: 0;
    border-radius: 12px;
    font-size: 17px;
}
button, .link {
    display: inline-block;
    margin: 12px 5px;
    padding: 13px 23px;
    border: 0;
    border-radius: 10px;
    background: #168bd2;
    color: white;
    font-size: 16px;
    text-decoration: none;
}
.card {
    max-width: 550px;
    margin: 18px auto;
    padding: 18px;
    background: #19263a;
    border: 1px solid #34445c;
    border-radius: 15px;
    text-align: right;
}
.card a { color: #55c8ff; }
.card p { color: #d2dbea; line-height: 1.8; }
</style>
</head>
<body>
<h1>OSAMA SEARCH</h1>
<p>ابحث واكتشف المعرفة</p>

<form action="/search">
<div>
<a class="link" href="https://www.google.com/search?q={{ q|urlencode }}" target="_blank">Google</a>
<a class="link" href="https://www.bing.com/search?q={{ q|urlencode }}" target="_blank">Bing</a>
<a class="link" href="https://search.yahoo.com/search?p={{ q|urlencode }}" target="_blank">Yahoo</a>
</div>
<input name="q" placeholder="اكتب ما تريد البحث عنه..." value="{{ q }}" required>
<br>
<button type="submit">ابحث الآن</button>
</form>

{% if message %}
<p>{{ message }}</p>
{% endif %}

{% for item in results %}
<div class="card">
<h3>{{ item.title }}</h3>
<p>{{ item.description }}</p>
<a href="{{  item.url }}" target="_blank">قراءة المقال</a>
<form action="/save" method="post">
<input type="hidden" name="title" value="{{ item.title }}">
<input type="hidden" name="description" value="{{ item.description }}">
<input type="hidden" name="url" value="{{ item.url }}">
<button type="submit">حفظ النتيجة</button>
</form>
</div>
{% endfor %}

{% if q %}
<a class="link" href="/">بحث جديد</a>
{% endif %}
</body>
</html>
"""

@app.route("/")
def home():
    return render_template_string(PAGE, q="", results=[], message="")

def book_search(query):
    try:
        response = requests.get(
            "https://openlibrary.org/search.json",
            params={"q": query, "limit": 10},
            timeout=15
        )
        response.raise_for_status()
        data = response.json()
        return [
            {
                "title": book.get("title", "بدون عنوان"),
                "author": ", ".join(book.get("author_name", [])[:3]),
                "url": "https://openlibrary.org" + book.get("key", "")
            }
            for book in data.get("docs", [])
        ]
    except requests.RequestException:
        return []

def research_search(query):
    try:
        response = requests.get(
            "https://api.crossref.org/works",
            params={"query": query, "rows": 8},
            headers={"User-Agent": "OSAMA_SEARCH/1.0"},
            timeout=20
        )
        response.raise_for_status()
        items = response.json()["message"]["items"]
        results = []

        for item in items:
            title = (item.get("title") or ["بدون عنوان"])[0]
            authors = item.get("author", [])
            names = [
                a.get("given", "") + " " + a.get("family", "")
                for a in authors[:3]
            ]
            year = item.get("published", {}).get(
                "date-parts", [[""]]
            )[0][0]
            doi = item.get("DOI", "")

            results.append({
                "title": title,
                "author": ", ".join(n.strip() for n in names),
                "year": year,
                "url": "https://doi.org/" + doi if doi else ""
            })

        return results
    except (requests.RequestException, ValueError, KeyError):
        return []

@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    results = []
    message = ""

    if q:
        try:
            api = "https://ar.wikipedia.org/w/api.php"
            params = {
                "action": "query",
                "list": "search",
                "srsearch": q,
                "format": "json",
                "srlimit": 10
            }
            response = requests.get(
                api,
                params=params,
                headers={"User-Agent": "OSAMA-SEARCH/1.0"},
                timeout=20
            )
            response.raise_for_status()
            data = response.json()

            for item in data["query"]["search"]:
                results.append({
                    "title": item["title"],
                  "description": item["snippet"].replace('<span class="searchmatch">', "").replace("</span>", ""),
                    "url": "https://ar.wikipedia.org/wiki/" +
                           quote_plus(item["title"].replace(" ", "_"))
                })

            if not results:
                message = "لم نجد نتائج. جرّب كلمات أخرى."

        except requests.RequestException:
            message = "تعذر الاتصال بويكيبيديا. تحقق من الإنترنت."
        except (ValueError, KeyError):
            message = "حدث خطأ في قراءة النتائج."

    if q:
        for book in book_search(q):
            results.append({
                "title": book["title"],
                "description": "المؤلف: " + (book["author"] or "غير معروف"),
                "url": book["url"]
            })

    if q:
        for paper in research_search(q):
            results.append({
                "title": paper["title"],
                "description": "بحث علمي - المؤلفون: " +
                    (paper["author"] or "غير معروف") +
                    " - سنة النشر: " + str(paper["year"]),
                "url": paper["url"]
            })

    return render_template_string(
        PAGE, q=q, results=results, message=message
    )

@app.route("/saved")
def saved():
    conn = sqlite3.connect("osama.db")
    conn.row_factory = sqlite3.Row
    results = conn.execute(
        "SELECT * FROM saved_results ORDER BY id DESC"
    ).fetchall()
    conn.close()

    return render_template_string("""
    <html lang="ar" dir="rtl">
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <body style="background:#101827;color:white;font-family:Arial;padding:20px">
    <h1>نتائجي المحفوظة</h1>
    {% for item in results %}
      <div style="background:#19263a;padding:18px;margin:15px 0;border-radius:12px">
        <h3>{{ item['title'] }}</h3>
        <p>{{ item['description'] }}</p>
        <a href="{{ item['url'] }}" style="color:#55c8ff">قراءة المقال</a>
      </div>
    {% else %}
      <p>لا توجد نتائج محفوظة حتى الآن.</p>
    {% endfor %}
    <a href="/" style="color:#55c8ff">العودة للبحث</a>
    </body>
    </html>
    """, results=results)
@app.route("/save", methods=["POST"])
def save():
    title = request.form.get("title", "")
    description = request.form.get("description", "")
    url = request.form.get("url", "")

    conn = sqlite3.connect("osama.db")
    conn.execute(
        "INSERT OR IGNORE INTO saved_results (title, description, url) VALUES (?, ?, ?)",
        (title, description, url)
    )
    conn.commit()
    conn.close()

    return redirect("/saved")
    
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
