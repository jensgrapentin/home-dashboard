# 🏠 Home Dashboard

Leichtgewichtiges, selbstgehostetes Familien- & Server-Dashboard für **Docker** und **TrueNAS SCALE** – zweisprachig (**Deutsch / English**), schnell und ohne externe Abhängigkeiten.

Lightweight, self-hosted family & server dashboard for **Docker** and **TrueNAS SCALE** — bilingual (**German / English**), fast, and zero external dependencies.

---

## ✨ Features / Funktionen

* **🎨 28 Themes & Auto-Tag/Nacht / 28 Themes & Auto Day/Night:**
  * 14 helle & 14 dunkle Farb-Themes sowie frei wählbare Tag- und Nacht-Themes für den **Auto (System)**-Modus + individuelle Kachel- & Button-Farben.
  * 14 light & 14 dark color themes, customizable Day & Night themes for **Auto (System)** mode, plus optional custom tile & button colors.
* **🖼️ Hintergründe & Live-Effekte / Wallpapers & Live Effects:**
  * 11 integrierte Farbverläufe, eigener Hintergrundbild-Upload (inkl. Auswahl & Löschen direkt in der UI), Abdunklungsregler sowie optionale **sanfte Farb-Bewegung** oder **schwebende Lichtpartikel**.
  * 11 built-in gradient backgrounds, custom wallpaper upload (with in-UI selector & deletion), dimming slider, plus optional **gentle color flow** or **floating light particles**.
* **🧩 Verschieb- & 2D-skalierbare Widgets / Draggable & 2D-Resizable Widgets:**
  * **Uhr & Datum:** Umschaltbar zwischen **Digital**, **Analog** (SVG) oder **Beides** sowie wählbarer **Zeitzone**.
  * **Wetter-Widget:** Live-Wetterdaten über Open-Meteo (Ortssuche, GPS oder interaktive Karte) oder lokale Wetterstationen (z. B. SDR-Wetter-JSON).
  * **System-Monitor:** Live-Balkendiagramme für **CPU**, **RAM**, **Speicher**, **Uptime**, **aktive Docker-Container** und **CPU-Temperatur** – jedes Element einzeln ein- oder ausblendbar.
  * **Termine & Alarme:** Wiederkehrende Erinnerungen mit optionalem Gong und **`ntfy.sh`-Push-Benachrichtigungen**.
* **🐳 Docker Auto-Discovery & Live-Status:**
  * Automatische Erkennung laufender Docker-Container mit passenden Icons, Kategorien und Live-Online-Statuspunkten.
* **🔖 Lesezeichen & Suche / Bookmarks & Search:**
  * Import & Export von Standard-`bookmarks.html`-Dateien (inkl. Vorschau & Kategorie-Zuweisung), Live-Filter und frei wählbare Suchmaschine (z. B. SearXNG, DuckDuckGo, Google, Startpage).
* **👥 Familienprofile & Shortcuts / Family Profiles & Shortcuts:**
  * Mehrere Benutzerprofile mit Emoji- oder Bild-Avataren, Profilein-/ausblendung, anpassbare Tastatur-Shortcuts sowie **1-Klick-ZIP-Backup & Restore**.

---

## 🚀 Installation (TrueNAS SCALE / Docker Compose)

In **TrueNAS SCALE** unter **Apps -> Discover Apps -> Install via YAML** (Custom App) oder per `docker-compose.yml` einfügen:

```yaml
services:
  home-dashboard:
    image: ghcr.io/jensgrapentin/home-dashboard:latest
    container_name: home-dashboard
    restart: unless-stopped
    ports:
      - "30080:8080"
    volumes:
      - /mnt/daten/apps/home-dashboard/data:/data
      - /var/run/docker.sock:/var/run/docker.sock:ro
    environment:
      - TZ=Europe/Berlin
```

*(Pfad `/mnt/daten/apps/home-dashboard/data` bei Bedarf an den eigenen Storage-Pool anpassen. Danach ist das Dashboard unter `http://<SERVER-IP>:30080` erreichbar.)*

---

## 🔄 Update

```bash
docker pull ghcr.io/jensgrapentin/home-dashboard:latest
```
Anschließend den Container neu starten (in TrueNAS SCALE: **Apps -> `home-dashboard` -> Edit -> Save**). Alle Daten, Icons, Hintergründe und Einstellungen bleiben im `/data`-Volume erhalten.
