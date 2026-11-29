# Labyrinth-Generator · Backrooms-Grundrisse

Erzeugt zufällige **Backrooms-Labyrinthe** als schematischen Grundriss (Draufsicht) auf einem **Voxel-Raster** und speichert sie als SVG im **Blaupausen-Stil**: keine Farben, nur Wände, Raster, Bemaßung und Schriftfeld.

![Beispiel: Blaupause](examples/backrooms-blaupause.svg)

## Starten

Du brauchst nur **Python 3.8+**, keine weiteren Pakete.

```bash
git clone https://github.com/ninohxe/labyrinth-generator.git
cd labyrinth-generator
python labyrinth.py
```

Danach liegt `labyrinth.svg` im Ordner. Du kannst die Datei in jedem Browser öffnen.

## Startfenster (ohne Kommandozeile)

**`start.pyw`** öffnet ein Fenster, in dem du alles per Maus einstellst:

- **Windows:** Doppelklick auf `start.pyw`
- **sonst:** `python start.pyw` (unter Windows geht auch `py start.pyw`)

Links stellst du Größe, Gänge, Räume, Ein- und Ausgang und die Darstellung ein. Rechts siehst du sofort die Vorschau, die sich bei jeder Änderung aktualisiert.

- **Neu erzeugen (F5):** neues Labyrinth mit neuem Seed. Mit „Seed festhalten“ bleibt der Seed gleich.
- **SVG speichern (Strg+S):** schreibt `labyrinth.svg` in den Programmordner. Mit „Speichern unter …“ wählst du einen anderen Ort.
- **Im Browser öffnen:** zeigt die gespeicherte Blaupause.
- **Befehl:** die passende Kommandozeile zu deinen Einstellungen, zum Kopieren.

Das Fenster nutzt Tkinter, das bei Python von python.org schon dabei ist. Unter Linux brauchst du eventuell noch `sudo apt install python3-tk`.

Ohne Git: Auf der GitHub-Seite **Code → Download ZIP** wählen, entpacken und `start.pyw` doppelklicken.

## Beispiele

```bash
# 120 × 80 Voxel, 40 % breite Gänge, 8 Räume, Eingang unten bei 30 %
python labyrinth.py -W 121 -L 81 --wide 40 --rooms 8 --entrance sued --entrance-pos 30

# Klassischer Irrgarten ohne Schleifen, schwarz auf weiß, mit Ausgang
python labyrinth.py --loops 0 --rooms 0 --style mono --entrance west --exit ost

# Weite, offene Backrooms: fast nur breite Gänge, viele Querverbindungen, Säulenhallen
python labyrinth.py -W 151 -L 101 --wide 90 --loops 60 --rooms 12 --pillars 100

# Gleiches Ergebnis noch einmal erzeugen
python labyrinth.py --seed 2026

# Raster zusätzlich als Text speichern (z. B. zum Nachbauen in Minecraft)
python labyrinth.py --txt grundriss.txt --ascii
```

![Beispiel: Mono](examples/labyrinth-mono.svg)

## Einstellungen

| Option | Standard | Bedeutung |
|---|---|---|
| `-W`, `--width` | 81 | Breite in Voxeln (x-Richtung) |
| `-L`, `--length` | 61 | Länge in Voxeln (y-Richtung) |
| `--wide` | 30 | Anteil **breiter** Gänge in % |
| `--narrow` | 70 | Anteil **schmaler** Gänge in %. Wenn du nur eine der beiden Optionen angibst, wird die andere auf 100 % ergänzt. Gibst du beide an, wird das Verhältnis genommen. |
| `--wide-width` | 3 | Breite eines breiten Gangs in Voxeln (ungerade) |
| `--narrow-width` | 1 | Breite eines schmalen Gangs in Voxeln (ungerade) |
| `--loops` | 20 | Querverbindungen in %: 0 = echter Irrgarten mit genau einem Weg, hoch = offene Backrooms |
| `-r`, `--rooms` | 5 | Anzahl der Räume |
| `--room-size` | auto | Kantenlänge der Räume in Voxeln, z. B. `7-15` |
| `--pillars` | 40 | Wahrscheinlichkeit in %, dass ein Raum Stützen bekommt |
| `-e`, `--entrance` | `sued` | Seite des Eingangs: `nord` / `sued` / `ost` / `west` (auch `oben` / `unten` / `links` / `rechts`, `n` / `s` / `o` / `w` oder `zufall`) |
| `--entrance-pos` | 50 | Position entlang der Seite in %: 0 = links bzw. oben, 100 = rechts bzw. unten. Auch `zufall` ist möglich. |
| `--exit` | – | Optionaler Ausgang, gleiche Angaben wie beim Eingang |
| `--exit-pos` | 50 | Position des Ausgangs in % |
| `-o`, `--out` | `labyrinth.svg` | Zieldatei |
| `--style` | `blueprint` | `blueprint` = weiß auf Blau, `mono` = schwarz auf weiß |
| `--cell` | 8 | Pixel pro Voxel in der SVG |
| `--title` | Backrooms – Grundriss | Titel im Schriftfeld |
| `--no-labels` | – | Raumbeschriftungen (R1, R2 …) ausblenden |
| `--txt DATEI` | – | Raster als Text speichern (`#` = Wand, `.` = Boden) |
| `--ascii` | – | Grundriss im Terminal anzeigen |
| `-s`, `--seed` | zufällig | Zufalls-Seed für reproduzierbare Ergebnisse |

`python labyrinth.py --help` zeigt alle Optionen.

## So funktioniert's

1. Die Fläche wird in ein grobes Raster geteilt. Die Rasterweite ist die Breite eines breiten Gangs plus ein Wand-Voxel.
2. Räume werden als Rechtecke auf das Raster gelegt, mit mindestens einer Rasterzelle Abstand zueinander.
3. Ein zufälliger Irrgarten (Growing-Tree-Algorithmus) verbindet alle Rasterpunkte. `--loops` fügt Querverbindungen hinzu.
4. Gerade Gangstücke werden als breit oder schmal markiert, bis der gewünschte Anteil erreicht ist.
5. Alles wird ins Voxel-Raster übertragen. Räume bekommen bei Bedarf Stützen, dann werden Ein- und Ausgang durch die Außenwand gebrochen.

Jeder Bodenbereich ist vom Eingang aus erreichbar. Wenn nicht genug Platz für alle gewünschten Räume ist, meldet das Skript das.

## Darstellung

- Das feine Raster zeigt einzelne Voxel, die stärkeren Linien liegen alle 10 Voxel.
- Wandmasse ist schraffiert, Wandkanten sind durchgezogen.
- Am Rand stehen Bemaßung und Koordinaten, rechts oben ein Nordpfeil.
- Das Schriftfeld enthält Maße, Anzahl der Räume, das tatsächliche Gangverhältnis, den Eingang und den Seed.
