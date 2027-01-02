# 🏠 Home Dashboard

Leichtgewichtiges, selbstgehostetes Familien- & Server-Dashboard für **Docker** und **TrueNAS SCALE** – zweisprachig (**Deutsch / English**), schnell und ohne externe Abhängigkeiten.

Lightweight, self-hosted family & server dashboard for **Docker** and **TrueNAS SCALE** — bilingual (**German / English**), fast, and zero external dependencies.

---

## ✨ Features / Funktionen

* **📱 Mobiler Modus & Einrichtungs-Assistent / Mobile Mode & Setup Wizard:**
  * Automatische Smartphone- & Tablet-Optimierung plus manueller Umschalter (**Auto / Mobil / Desktop**) sowie **Vollbild-Modus (`⛶`)** in der Kopfzeile sowie geführter **3-Schritte-Einrichtungs-Assistent** beim Erststart, auf neuen Geräten oder nach dem Zurücksetzen (inkl. aller 28 Themes).
  * Automatic smartphone & tablet optimization plus manual view switcher (**Auto / Mobile / Desktop**) plus **Fullscreen mode (`⛶`)** in the header, and a guided **3-step Setup Wizard** on first launch, new devices, or reset (including all 28 themes).
* **🎨 28 Themes, Auto-Tag/Nacht & einheitliche UI / 28 Themes, Auto Day/Night & Unified UI:**
  * 14 helle & 14 dunkle Farb-Themes, frei wählbare Tag- und Nacht-Themes mit **automatischer Umschaltung nach Sonnenaufgang & Sonnenuntergang** am eingestellten Standort, durchgehend theme-gestylte Auswahlmenüs & Regler sowie 1-Klick-Reset auf Standard-Design.
  * 14 light & 14 dark color themes, customizable Day & Night themes with **automatic switching based on local sunrise & sunset** at your configured location, fully theme-styled custom dropdowns & sliders, plus a 1-click reset to default design.
* **🖼️ Hintergründe & Live-Effekte / Wallpapers & Live Effects:**
  * 11 integrierte Farbverläufe, eigener Hintergrundbild-Upload (inkl. Auswahl & Löschen direkt in der UI), Abdunklungsregler für Bilder **und Farbverläufe** sowie optionale **sanfte Farb-Bewegung** oder **schwebende Lichtpartikel**.
  * 11 built-in gradient backgrounds, custom wallpaper upload (with in-UI selector & deletion), dimming slider for images **and gradients**, plus optional **gentle color flow** or **floating light particles**.
* **🧩 Verschieb- & 2D-skalierbare Widgets / Draggable & 2D-Resizable Widgets:**
  * **Uhr & Datum:** Umschaltbar zwischen **Digital**, **Analog** (SVG) oder **Beides** sowie wählbarer **Zeitzone**.
  * **Wetter-Widget:** Live-Wetterdaten über Open-Meteo (Ortssuche, GPS oder interaktive Karte) oder lokale Wetterstationen (z. B. SDR-Wetter-JSON).
  * **System-Monitor:** Live-Balkendiagramme für **CPU**, **belegten RAM**, **Speicherbelegung** (inkl. optionaler ZFS-Pool-Unterstützung in `TiB`), **Uptime**, **aktive Docker-Container** (ohne Einmal-Init-Helfer) und **CPU-Temperatur** – jedes Element einzeln ein- oder ausblendbar.
  * **📆 Kalender, Termine, Schichtplan & Statistik:** Eigenes Kalender-Center in der Kopfleiste mit **Listen-, Wochen-, Monats- (inkl. Kalenderwochen) und Jahresansicht**, Projektion von Wiederholungsterminen, farbigen Kalendern (pro Profil per `👁️` ein-/ausblendbar), frei konfigurierbaren **Schnell-Vorlagen mit Kürzeln (z. B. `24`, `U`, `K`, `F`) & Stundenzahl**, **Statistik mit Soll-/Ist-Stundenvergleich**, sauberer Druckansicht (inkl. nativem Android-Druck-/PDF-Dialog), vergrößerbaren Dialogfenstern mit Vektor-Icons, **JSON- & `.ics`-Export/Import**, Gong-Ton und ntfy.sh-Push-Benachrichtigungen.
  * **📆 Calendar, Events, Shift Planner & Statistics:** Dedicated Calendar Center in the top header featuring **List, Week, Month (with ISO week numbers), and Year views**, recurring event projection, color-coded calendars (toggleable per profile via `👁️`), customizable **Quick Presets with short codes (e.g., `24`, `V`, `S`) & configurable hours**, **Statistics with target vs. actual hours comparison**, clean print layout (with native Android Print/PDF dialog support), resizable/maximizable modal windows with vector icons, **JSON & `.ics` export/import**, alarm chime, and ntfy.sh push notifications.
* **🐳 Docker & TrueNAS Auto-Discovery, Live-Status & Server-Steuerung:**
  * Automatische Erkennung laufender Docker-Container sowie der **TrueNAS SCALE Web-UI** (inkl. Reverse-Proxy-Port-Erkennung), Live-Online-Statuspunkte und gesicherter **Server-Neustart / Herunterfahren** mit Bestätigungsdialog.
  * Automatic discovery of running Docker containers and the **TrueNAS SCALE Web UI** (including reverse-proxy port detection), live online status indicators, plus confirmed **host server reboot / shutdown** controls.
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
      - "3000:8080"
    volumes:
      - /mnt/daten/apps/home-dashboard/data:/data
      - /var/run/docker.sock:/var/run/docker.sock:ro
    environment:
      - TZ=Europe/Berlin
```

*(Pfad `/mnt/daten/apps/home-dashboard/data` bei Bedarf an den eigenen Storage-Pool anpassen. Danach ist das Dashboard unter `http://<SERVER-IP>:3000` erreichbar.)*

---

## 🔄 Update

```bash
docker pull ghcr.io/jensgrapentin/home-dashboard:latest
```
Anschließend den Container neu starten (in TrueNAS SCALE: **Apps -> `home-dashboard` -> Edit -> Save**). Alle Daten, Icons, Hintergründe und Einstellungen bleiben im `/data`-Volume erhalten.
