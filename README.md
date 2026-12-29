# 🏠 Home Dashboard

A lightweight, self-hosted, multi-user **Home Dashboard** built for TrueNAS SCALE, Docker, and Home Labs.  
Ein schlankes, selbstgehostetes Multi-User-**Home-Dashboard** für TrueNAS SCALE, Docker und das eigene Heimnetzwerk.

## ✨ Features / Funktionen

- **Multi-User Profiles:** Individual themes, avatars, custom background images, tile sizes, and hidden/reordered tiles per family member.
- **13 Built-in Themes + Custom Tile Colors:** Auto (System), Midnight, Daylight, Aurora (Nord), Emerald Forest, Deep Ocean, Sunset, Cyberpunk, Dracula, Pastel Night, Amber Terminal, Warm Paper, and OLED Black.
- **3,600+ Searchable Icons + Local Offline Cache:** Integrated icon picker powered by `dashboard-icons` with automatic local caching and emoji support.
- **Live Status Indicators:** Real-time online/offline status dots for local ports and HTTP/HTTPS domains.
- **Auto-Discovery for Docker Apps:** One-click scan of running Docker containers with automatic category assignment.
- **Drag & Drop Everything:** Reorder tiles, move tiles across categories, and reorder entire categories freely.
- **Weather Widget + Location Picker:** Supports local weather APIs, Open-Meteo, and `wttr.in` with city search, GPS, and embedded OpenStreetMap preview.
- **Clock, Date & Recurring Events with `ntfy.sh`:** Schedule one-time or recurring reminders with snooze, push notifications via `ntfy.sh`, and optional browser chime.
- **Combined Search, Live Filter & History:** Instant tile filtering while typing plus web search with deletable search history.
- **1-Click ZIP Backup & Restore:** Full SQLite database export and import directly from the UI.

## 🚀 Quick Start (Docker Compose)

```yaml
services:
  home-dashboard:
    image: ghcr.io/jensgrapentin/home-dashboard:latest
    container_name: home-dashboard
    ports:
      - "3000:8080"
    volumes:
      - ./data:/data
      - /var/run/docker.sock:/var/run/docker.sock:ro
    restart: unless-stopped
```

## 📄 License

MIT License – Copyright (c) 2026 Jens Grapentin
