from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
import math

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "docs" / "demo"
ASSETS = DEMO / "presentation-assets"
OUT = DEMO / "PondIQ-Mysuru-Hackathon-Pitch.pptx"
W, H = 13.333, 7.5
FONT = "DejaVu Sans"
MONO = "DejaVu Sans Mono"
C = {
    "paper": "F5F7F2", "white": "FFFFFF", "ink": "183328",
    "forest": "14563C", "green": "1B7752", "mint": "BDE4CA",
    "sage": "DCEBE0", "teal": "4E8F86", "muted": "5B7064",
    "subtle": "819287", "line": "D6E1D7", "pale": "EAF1E9",
    "amber": "C58A2D", "amberbg": "FBF1DB", "red": "B44B3F",
    "redbg": "F8E7E3", "dark": "10271D", "dark2": "1A3B2C",
    "dark3": "254A38", "softwhite": "E9F1EA", "black": "111D16"
}
prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
blank = prs.slide_layouts[6]

def rgb(value):
    return RGBColor.from_string(value)

def rect(sl, x, y, w, h, fill, line=None, radius=0.12, transparency=0):
    shp = sl.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    shp.fill.transparency = transparency
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(0.8)
    else:
        shp.line.fill.background()
    if radius:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    return shp

def circle(sl, x, y, d, fill=None, line=None, width=1.3, transparency=0):
    shp = sl.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    if fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = rgb(fill)
        shp.fill.transparency = transparency
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(width)
    else:
        shp.line.fill.background()
    return shp

def txt(sl, value, x, y, w, h, size=14, color=None, bold=False,
        align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, font=FONT,
        margin=0.02, italic=False, char_spacing=None):
    box = sl.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = valign
    lines = str(value).split("\n")
    for i, line_text in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(2)
        p.font.name = font
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.italic = italic
        p.font.color.rgb = rgb(color or C["ink"])
        r = p.add_run()
        r.text = line_text
        r.font.name = font
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = rgb(color or C["ink"])
    return box

def connector(sl, x1, y1, x2, y2, color=None, width=1.5):
    shp = sl.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                  Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    shp.line.color.rgb = rgb(color or C["line"])
    shp.line.width = Pt(width)
    return shp

def pill(sl, label, x, y, w, fill=None, fg=None, border=None):
    rect(sl, x, y, w, 0.29, fill or C["sage"], border, radius=0.16)
    txt(sl, label.upper(), x+0.10, y+0.045, w-0.20, 0.17, 7.6,
        fg or C["forest"], True, valign=MSO_ANCHOR.MIDDLE)

def image_fit(sl, path, x, y, w, h, frame=True, pad=0.07):
    path = Path(path)
    if not path.exists():
        rect(sl, x, y, w, h, C["pale"], C["line"])
        txt(sl, "PRODUCT SCREENSHOT NOT AVAILABLE", x+0.2, y+h/2-0.1,
            w-0.4, 0.25, 8, C["muted"], True, align=PP_ALIGN.CENTER)
        return None
    if frame:
        rect(sl, x, y, w, h, C["white"], C["line"], radius=0.10)
        x += pad; y += pad; w -= 2*pad; h -= 2*pad
    with Image.open(path) as im:
        iw, ih = im.size
    scale = min(w/iw, h/ih)
    pw, ph = iw*scale, ih*scale
    px, py = x+(w-pw)/2, y+(h-ph)/2
    return sl.shapes.add_picture(str(path), Inches(px), Inches(py),
                                 width=Inches(pw), height=Inches(ph))

def add_footer(sl, page, dark=False, label="PONDIQ  /  MYSURU HACKATHON"):
    color = "B8C9BC" if dark else C["subtle"]
    line_color = "355345" if dark else C["line"]
    connector(sl, 0.62, 7.08, 12.72, 7.08, line_color, 0.65)
    txt(sl, label, 0.66, 7.16, 7.8, 0.15, 6.8, color, True)
    txt(sl, f"{page:02d}", 12.0, 7.13, 0.65, 0.18, 8, C["amber"] if dark else C["green"],
        True, align=PP_ALIGN.RIGHT)

def slide_base(section, title, subtitle="", dark=False):
    sl = prs.slides.add_slide(blank)
    bg = C["dark"] if dark else C["paper"]
    sl.background.fill.solid()
    sl.background.fill.fore_color.rgb = rgb(bg)
    if dark:
        rect(sl, 0, 0, 0.075, H, C["amber"], radius=0)
        tc, sc = C["softwhite"], "B7CABE"
    else:
        rect(sl, 0, 0, 0.075, H, C["green"], radius=0)
        tc, sc = C["ink"], C["muted"]
    pill(sl, section, 0.72, 0.38, min(max(1.55, len(section)*0.075), 3.25),
         fill=C["dark2"] if dark else C["sage"],
         fg=C["mint"] if dark else C["forest"])
    txt(sl, title, 0.72, 0.88, 11.9, 0.72, 27, tc, True)
    if subtitle:
        txt(sl, subtitle, 0.76, 1.64, 11.6, 0.45, 10.5, sc)
    add_footer(sl, len(prs.slides), dark=dark)
    return sl

def numbered_step(sl, n, title, body, x, y, w, accent=None, dark=False):
    accent = accent or C["green"]
    bg = C["dark2"] if dark else C["white"]
    border = C["dark3"] if dark else C["line"]
    circle(sl, x, y, 0.34, fill=accent)
    txt(sl, f"{n:02d}", x, y+0.075, 0.34, 0.15, 7.8, C["white"], True,
        align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    txt(sl, title, x, y+0.47, w, 0.35, 12, C["softwhite"] if dark else C["ink"], True)
    txt(sl, body, x, y+0.91, w, 0.64, 8.8, "B8CABE" if dark else C["muted"])

def add_crop_assets():
    crops = {
        "simulator-crop.png": ("simulator-pondiq.png", (0, 360, 1440, 1190)),
        "hardware-crop.png": ("hardware-pondiq.png", (0, 55, 1440, 865))
    }
    for dest, (src, box) in crops.items():
        sp = ASSETS / src
        if sp.exists():
            with Image.open(sp) as im:
                im.crop(box).save(ASSETS/dest)

add_crop_assets()

# 01 — Cover
sl = prs.slides.add_slide(blank)
sl.background.fill.solid(); sl.background.fill.fore_color.rgb = rgb(C["dark"])
rect(sl, 0, 0, 0.075, H, C["amber"], radius=0)
for d, outline, alpha in [(5.4, C["dark3"], 5), (4.2, "315C45", 0), (3.0, C["green"], 0)]:
    circle(sl, 8.35+(5.4-d)/2, 0.4+(5.4-d)/2, d, line=outline, width=1.0, transparency=alpha)
pill(sl, "MYSURU  /  HACKATHON PITCH", 0.82, 0.75, 2.72, C["dark2"], C["mint"])
txt(sl, "PondIQ", 0.82, 1.42, 5.65, 0.96, 49, C["softwhite"], True)
txt(sl, "From pond reading\nto accountable response.", 0.86, 2.58, 5.95, 1.48, 29, C["mint"], True)
txt(sl, "A read-only operations layer for freshwater hatcheries — built around the instruments farms already use.", 0.90, 4.48, 5.6, 0.78, 14, "D0DDD3")
pill(sl, "ENGINEERING PROTOTYPE  ·  NOT FIELD VALIDATED", 0.90, 5.68, 3.64, C["dark2"], C["amber"])
txt(sl, "Mysuru, Karnataka  ·  08 December 2026", 0.91, 6.42, 5.6, 0.28, 9, "B8CABE")
image_fit(sl, ASSETS/"landing-pondiq.png", 7.1, 1.1, 5.55, 4.1, True, 0.07)
txt(sl, "OBSERVE   /   VALIDATE   /   RESPOND   /   VERIFY", 7.25, 5.52, 5.2, 0.3, 8.5, C["mint"], True, align=PP_ALIGN.CENTER)
add_footer(sl, 1, dark=True)

# 02 — Problem
sl = slide_base("01  /  PROBLEM HYPOTHESIS",
                "A reading is not a completed response.",
                "The risk is not only a low number. It is uncertainty about whether the number is trustworthy and what happened next.")
txt(sl, "The missing operational thread", 0.82, 2.34, 4.4, 0.36, 16, C["ink"], True)
stages = [
    ("01", "MEASURE", "A pond check or sensor reading"),
    ("02", "VALIDATE", "Method, freshness and calibration"),
    ("03", "RESPOND", "Who owns the incident and action?"),
    ("04", "HAND OVER", "What did the next shift inherit?")
]
for i,(n,t,b) in enumerate(stages):
    x=0.86+i*3.08
    rect(sl,x,3.0,2.65,1.62,C["white"],C["line"])
    txt(sl,n,x+0.18,3.18,0.5,0.28,11,C["amber"],True)
    txt(sl,t,x+0.18,3.58,2.25,0.28,13,C["green"],True)
    txt(sl,b,x+0.18,3.98,2.25,0.48,9,C["muted"])
    if i<3:
        connector(sl,x+2.72,3.78,x+3.00,3.78,C["amber"],2)
rect(sl,0.84,5.15,11.55,0.92,C["amberbg"],"E8D8B2")
txt(sl,"VALIDATION STATUS",1.07,5.37,1.85,0.2,8,C["amber"],True)
txt(sl,"This is a problem hypothesis for operator discovery — not a finding from completed farmer interviews or a verified local customer quote.",3.0,5.27,8.95,0.45,10,C["ink"])
txt(sl,"PondIQ tests whether one traceable workflow can reduce ambiguity around observations, action ownership and shift handover.",0.9,6.34,11.4,0.32,11,C["forest"],True)

# 03 — Mysuru context
sl = slide_base("02  /  LOCAL CONTEXT",
                "Mysuru has a real aquaculture ecosystem to learn from.",
                "District-level context supports a focused discovery wedge. It does not prove software demand or define our addressable market.")
metrics = [
    ("229","fish ponds","reported in district plan",C["green"]),
    ("77 ha","water spread","combined reported pond area",C["teal"]),
    ("2 / 3 / 6","hatcheries · seed farms · rearing centres","facility counts in the plan",C["amber"])
]
for i,(v,l,sub,ac) in enumerate(metrics):
    x=0.85+i*4.08
    txt(sl,v,x,2.65,3.4,0.82,37,ac,True)
    rect(sl,x,3.56,3.35,0.04,ac,radius=0)
    txt(sl,l,x,3.78,3.35,0.46,15,C["ink"],True)
    txt(sl,sub,x,4.29,3.35,0.55,9,C["muted"])
rect(sl,0.85,5.2,11.55,0.78,C["white"],C["line"])
txt(sl,"7,047",1.08,5.32,1.6,0.42,21,C["green"],True)
txt(sl,"fisheries families reported across the wider sector — not all pond farmers and not our customer count.",2.85,5.38,8.85,0.28,9.5,C["muted"])
txt(sl,"Source: NABARD, Mysuru District Potential Linked Credit Plan 2026–27, Fisheries section, printed pp. 77–78. Reported indicators are not a live census.",0.9,6.32,11.4,0.28,8,C["subtle"])

# 04 — Product proposition
sl = slide_base("03  /  PRODUCT THESIS",
                "PondIQ sits around existing instruments — not in place of them.",
                "The first release is a read-only operations workflow. It makes provenance, response ownership and verification visible.")
# left source stack
rect(sl,0.85,2.55,2.25,2.58,C["white"],C["line"])
txt(sl,"OBSERVATION SOURCES",1.05,2.76,1.86,0.26,8,C["subtle"],True)
for i,(a,b) in enumerate([("Handheld meter","Operator entered"),("Approved gateway","Read-only profile"),("Simulator","Synthetic only")]):
    yy=3.18+i*0.58
    circle(sl,1.08,yy+0.05,0.16,fill=[C["amber"],C["teal"],C["subtle"]][i])
    txt(sl,a,1.37,yy,1.45,0.2,9,C["ink"],True)
    txt(sl,b,1.37,yy+0.21,1.42,0.18,7.3,C["muted"])
connector(sl,3.1,3.82,4.0,3.82,C["green"],2)
# middle product
rect(sl,4.03,2.36,4.1,3.0,C["dark"],C["dark"])
txt(sl,"PONDIQ OPERATIONS LAYER",4.34,2.69,3.45,0.35,11,C["mint"],True)
txt(sl,"One traceable record",4.34,3.25,3.38,0.5,19,C["softwhite"],True)
for i,t in enumerate(["Data quality + freshness","Pond risk + priority","Human acknowledgement","Response + recovery evidence"]):
    circle(sl,4.38,4.02+i*0.31,0.1,fill=[C["mint"],C["amber"],C["teal"],C["mint"]][i])
    txt(sl,t,4.61,3.97+i*0.31,3.15,0.19,8.3,"D3E1D6")
connector(sl,8.14,3.82,9.03,3.82,C["green"],2)
# right outcome
rect(sl,9.07,2.55,3.25,2.58,C["white"],C["line"])
txt(sl,"HUMAN-LED OUTCOME",9.32,2.76,2.7,0.26,8,C["subtle"],True)
txt(sl,"A named owner.\nA recorded action.\nA later verification.\nA clean handover.",9.34,3.25,2.55,1.28,15,C["forest"],True)
pill(sl,"READ-ONLY  /  NO AUTONOMOUS ACTUATION",0.91,5.84,3.45,C["amberbg"],C["amber"])

# 05 — Traceable workflow
sl = slide_base("04  /  OPERATOR WORKFLOW",
                "Seven steps turn an observation into a traceable incident.",
                "Each step answers one practical question — including what the next shift needs to know.")
flow = [
    ("01","OBSERVE","What was read?"),
    ("02","VALIDATE","Can we trust it?"),
    ("03","PRIORITISE","Which pond first?"),
    ("04","ACKNOWLEDGE","Who owns it?"),
    ("05","RESPOND","What was done?"),
    ("06","VERIFY","Did conditions recover?"),
    ("07","HAND OVER","What remains open?")
]
for i,(n,t,b) in enumerate(flow):
    x=0.46+i*1.82
    circle(sl,x+0.55,2.8,0.48,fill=C["green"] if i not in (3,5) else C["amber"])
    txt(sl,n,x+0.55,2.93,0.48,0.17,8,C["white"],True,align=PP_ALIGN.CENTER)
    if i<6: connector(sl,x+1.05,3.04,x+1.78,3.04,C["line"],2)
    txt(sl,t,x+0.02,3.55,1.54,0.3,9.4,C["ink"],True,align=PP_ALIGN.CENTER)
    txt(sl,b,x+0.02,3.94,1.54,0.55,8.1,C["muted"],align=PP_ALIGN.CENTER)
rect(sl,0.88,5.12,11.45,0.86,C["sage"],C["line"])
txt(sl,"DESIGN RULE",1.1,5.38,1.25,0.2,8,C["forest"],True)
txt(sl,"A software command is not proof that a physical aerator operated. Command, feedback and verified recovery remain distinct states.",2.62,5.25,9.3,0.46,10,C["ink"],True)

# 06 — Public product UI
sl = slide_base("05  /  PRODUCT EXPERIENCE",
                "The public site explains the product before asking for a login.",
                "The first view identifies the read-only scope, shows a synthetic five-pond fixture and directs judges to the interactive simulator.")
image_fit(sl, ASSETS/"landing-pondiq.png", 0.82, 2.25, 8.15, 4.48, True, 0.08)
callouts = [
    ("01","SCOPE FIRST","Read-only prototype; no live farm connection."),
    ("02","VISIBLE RISK","Synthetic pond conditions are labelled as demo data."),
    ("03","CLEAR NEXT STEP","Public simulator works without an account.")
]
for i,(n,t,b) in enumerate(callouts):
    y=2.6+i*1.16
    txt(sl,n,9.35,y,0.44,0.25,10,C["amber"],True)
    txt(sl,t,9.92,y,2.5,0.27,10,C["green"],True)
    txt(sl,b,9.92,y+0.36,2.43,0.55,8.6,C["muted"])
txt(sl,"Live product route: pondiq.vercel.app",9.36,6.18,2.8,0.28,8.5,C["forest"],True)

# 07 — Simulator
sl = slide_base("06  /  INTERACTIVE DEMONSTRATION",
                "Repeatable scenarios make the failure modes inspectable.",
                "The five-pond browser simulator lets a judge change inputs and observe risk, data-quality and controller decisions.")
image_fit(sl, ASSETS/"simulator-crop.png", 0.78, 2.24, 8.25, 4.52, True, 0.07)
scenario_data = [
    ("LOW DO","Threshold trigger",C["amber"]),
    ("FAULT / STALE","Validity interlock",C["red"]),
    ("RECOVERY","Hysteresis release",C["green"]),
    ("DRIFT / FAILURE","Injected scenario",C["teal"])
]
for i,(a,b,ac) in enumerate(scenario_data):
    y=2.55+i*0.8
    rect(sl,9.34,y,0.14,0.46,ac,radius=0)
    txt(sl,a,9.62,y,2.35,0.23,9,C["ink"],True)
    txt(sl,b,9.62,y+0.29,2.55,0.23,8,C["muted"])
rect(sl,9.34,5.88,2.92,0.65,C["amberbg"],"E8D8B2")
txt(sl,"ALL READINGS ARE SYNTHETIC.\nNo physical probe or aerator is connected.",9.52,6.01,2.55,0.38,7.6,C["amber"],True)

# 08 — Evidence export
sl = slide_base("07  /  INCIDENT EVIDENCE",
                "A demo incident can be exported and inspected.",
                "The versioned JSON bundle preserves scenario context and the controller's reasoning — useful for review, not an immutable record.")
rect(sl,0.82,2.32,6.25,4.2,C["dark"],C["dark"])
json_lines = [
    "{",
    '  "schema": "pondiq.incident-evidence.v1",',
    '  "provenance": "SYNTHETIC — browser generated",',
    '  "quality_flags": ["VALID_SYNTHETIC"],',
    '  "decision_reason": "DO below illustrative ON threshold",',
    '  "recent_samples": [ ... ],',
    '  "event_trace": [ ... ],',
    '  "integrity": { "algorithm": "SHA-256", ... }',
    "}"
]
for i,line in enumerate(json_lines):
    col = C["mint"] if i in (0,1,8) else ("E5B86B" if "SYNTHETIC" in line or "SHA-256" in line else "D7E4D9")
    txt(sl,line,1.12,2.65+i*0.39,5.65,0.26,9.1,col,False,font=MONO)
items = [
    ("PROVENANCE","Synthetic source is explicit"),
    ("VALIDATION","Quality flags and input state"),
    ("DECISION TRACE","Threshold, reason and samples"),
    ("INTEGRITY","Unsigned, recomputable SHA-256 digest")
]
for i,(a,b) in enumerate(items):
    y=2.54+i*0.86
    circle(sl,7.66,y+0.02,0.20,fill=[C["green"],C["amber"],C["teal"],C["red"]][i])
    txt(sl,a,8.02,y,3.5,0.23,9,C["forest"],True)
    txt(sl,b,8.02,y+0.3,3.55,0.28,8.6,C["muted"])
rect(sl,7.62,6.08,4.55,0.48,C["redbg"],"EACFC9")
txt(sl,"Not a digital signature or tamper-proof ledger.",7.81,6.22,4.13,0.18,8,C["red"],True)

# 09 — Technical architecture
sl = slide_base("08  /  TECHNICAL ARCHITECTURE",
                "Three origins. One validated operations record.",
                "The system distinguishes operator-entered, vendor-read and simulated observations before they reach the workflow.")
sources = [
    ("MANUAL","Operator entry","LIVE_UNVERIFIED",C["amber"]),
    ("YSI ODO/T RTU","Read-only profile","No physical probe test",C["teal"]),
    ("SIMULATOR / ESP32","Synthetic input","Non-production only",C["subtle"])
]
for i,(a,b,c,ac) in enumerate(sources):
    y=2.5+i*1.02
    rect(sl,0.82,y,2.4,0.78,C["white"],C["line"])
    rect(sl,0.82,y,0.06,0.78,ac,radius=0)
    txt(sl,a,1.02,y+0.11,2.0,0.2,8.2,C["forest"],True)
    txt(sl,b+"  ·  "+c,1.02,y+0.39,2.02,0.22,7.1,C["muted"])
connector(sl,3.27,3.66,4.02,3.66,C["green"],2)
rect(sl,4.05,2.64,2.5,2.05,C["dark"],C["dark"])
txt(sl,"INGEST + VALIDATE",4.32,2.92,1.95,0.3,10,C["mint"],True)
txt(sl,"Identity\nFreshness\nQuality\nTenant scope",4.35,3.45,1.8,1.05,12,C["softwhite"],True)
connector(sl,6.58,3.66,7.25,3.66,C["green"],2)
rect(sl,7.28,2.64,2.0,2.05,C["white"],C["line"])
txt(sl,"PERSIST",7.58,2.97,1.4,0.28,10,C["forest"],True)
txt(sl,"PostgreSQL\nAudit events\nReading history",7.58,3.45,1.42,0.8,9,C["muted"])
connector(sl,9.32,3.66,9.97,3.66,C["green"],2)
rect(sl,10.0,2.64,2.48,2.05,C["sage"],C["line"])
txt(sl,"OPERATOR WORKFLOW",10.25,2.95,2.0,0.3,9.4,C["forest"],True)
txt(sl,"Priority queue\nAcknowledge\nResponse / verify\nShift handover",10.27,3.43,1.94,1.0,9,C["ink"])
rect(sl,0.86,5.46,11.48,0.7,C["amberbg"],"E8D8B2")
txt(sl,"Boundary",1.08,5.7,0.85,0.2,8,C["amber"],True)
txt(sl,"Production actuation is disabled by default. Emulator packets are not accepted as production physical telemetry.",2.13,5.62,9.85,0.3,9.2,C["ink"],True)

# 10 — Hardware
sl = slide_base("09  /  HARDWARE PROOF-OF-CONCEPT",
                "The ESP32-S3 logic is emulated — not installed in a pond.",
                "The compiled proof-of-concept exercises a synthetic ADC input, fault/mode buttons and a GPIO command LED.")
image_fit(sl, ASSETS/"hardware-crop.png", 0.78, 2.25, 7.08, 4.42, True, 0.06)
txt(sl,"ESP32-S3 / WOKWI + ESPRESSIF EMULATOR",8.16,2.48,4.25,0.23,8,C["green"],True)
pins = [("GPIO 4","Potentiometer · synthetic DO"),
        ("GPIO 17","Fault injection button"),
        ("GPIO 16","AUTO / MANUAL mode"),
        ("GPIO 18","Green LED · command only")]
for i,(a,b) in enumerate(pins):
    y=2.93+i*0.52
    rect(sl,8.16,y,0.92,0.31,C["dark"],radius=0.09)
    txt(sl,a,8.25,y+0.075,0.75,0.16,7.5,C["mint"],True)
    txt(sl,b,9.23,y+0.055,3.1,0.22,8.2,C["ink"])
rect(sl,8.14,5.13,4.34,1.43,C["white"],C["line"])
image_fit(sl, ASSETS/"tinkercad-wiring-pondiq.png", 8.27, 5.36, 1.54, 0.82, False)
txt(sl,"TINKERCAD UNO LOGIC DEMO",9.96,5.31,2.25,0.23,8.5,C["amber"],True)
txt(sl,"Arduino Uno R3 · A0 / D2 / D3 / D9. Wiring + sketch are prepared in the repo.",9.96,5.63,2.25,0.48,7.4,C["muted"])
txt(sl,"Project URL supplied; editor contents pending inspection.",9.96,6.17,2.25,0.26,7.0,C["amber"],True)
txt(sl,"No calibrated probe · no relay · no motor · no mains · no live aerator.",0.93,6.76,11.2,0.2,8.6,C["red"],True)

# 11 — Competition / positioning
sl = slide_base("10  /  POSITIONING",
                "Water-quality monitoring is an established category.",
                "PondIQ should not claim to be the first DO monitor or automated aeration system.")
# market baseline table
rect(sl,0.84,2.42,5.55,3.64,C["white"],C["line"])
txt(sl,"EXISTING MARKET",1.12,2.68,2.4,0.23,8,C["subtle"],True)
providers=[("AIOTA","Pond monitoring and control"),("BudMore","Multi-pond water-quality platform"),("Eruvaka","Pond monitoring and automation")]
for i,(a,b) in enumerate(providers):
    y=3.16+i*0.82
    txt(sl,a,1.14,y,1.24,0.29,12,C["ink"],True)
    txt(sl,b,2.56,y+0.02,3.35,0.28,9,C["muted"])
    if i<2: connector(sl,1.12,y+0.55,6.02,y+0.55,C["line"],0.7)
rect(sl,6.82,2.42,5.6,3.64,C["dark"],C["dark"])
txt(sl,"PONDIQ DIFFERENTIATION HYPOTHESIS",7.12,2.68,4.8,0.23,8,C["mint"],True)
txt(sl,"A vendor-neutral-in-design\nincident and handover record.",7.12,3.12,4.8,0.86,21,C["softwhite"],True)
txt(sl,"Test whether farms value a consistent layer for:",7.14,4.25,4.7,0.28,9,"B8CABE")
for i,t in enumerate(["Observation provenance and freshness","Human response ownership","Recovery verification and shift handover"]):
    circle(sl,7.18,4.74+i*0.37,0.1,fill=C["mint"])
    txt(sl,t,7.41,4.7+i*0.37,4.4,0.23,8.5,C["softwhite"])
txt(sl,"Desk research only. Competitor capabilities are summarised from public product descriptions; this is not a full product teardown or proof of a moat.",0.91,6.36,11.5,0.28,8,C["subtle"])

# 12 — Business model
sl = slide_base("11  /  BUSINESS MODEL HYPOTHESIS",
                "Sell the workflow first. Validate the price before scaling.",
                "The initial model avoids forcing a new probe purchase. All pricing below is a test hypothesis, not a rate card.")
models = [
    ("FARM","Per-pond subscription","Daily operations records, alert workflows and reporting."),
    ("FPO / GROUP","Group agreement","Shared onboarding, operator training and consolidated reporting."),
    ("INTEGRATION","Setup + support","Partner-led connection to authorised, compatible instruments.")
]
for i,(tag,title,body) in enumerate(models):
    x=0.86+i*4.08
    pill(sl,tag,x+0.02,2.52,1.25,C["sage"],C["forest"])
    txt(sl,title,x,3.05,3.5,0.38,15,C["ink"],True)
    txt(sl,body,x,3.54,3.35,0.72,9,C["muted"])
txt(sl,"PRICE TEST",0.92,4.82,1.3,0.25,8,C["amber"],True)
prices=[("₹199","LOW"),("₹299","BASE"),("₹499","HIGH")]
for i,(v,l) in enumerate(prices):
    x=2.46+i*2.36
    rect(sl,x,4.66,2.05,0.92,C["white"],C["line"])
    txt(sl,v,x+0.15,4.78,1.0,0.35,21,C["green"],True)
    txt(sl,"/ pond / month",x+0.15,5.19,1.4,0.17,7.6,C["muted"])
    txt(sl,l,x+1.38,4.87,0.5,0.17,7,C["subtle"],True,align=PP_ALIGN.RIGHT)
rect(sl,9.87,4.66,2.44,0.92,C["amberbg"],"E8D8B2")
txt(sl,"100 ponds × ₹299",10.04,4.81,2.05,0.2,8,C["amber"],True)
txt(sl,"₹3.588 lakh / year",10.04,5.12,2.0,0.24,12,C["ink"],True)
txt(sl,"Illustrative arithmetic only — not customers, revenue, TAM or validated willingness to pay. Excludes onboarding, travel, support, tax and infrastructure costs.",0.96,6.18,11.35,0.36,8.3,C["subtle"])

# 13 — 90-day plan
sl = slide_base("12  /  VALIDATION PLAN",
                "A 90-day path from discovery to a decision.",
                "The next milestone is a supervised, read-only pilot — not autonomous aeration.")
phases = [
    ("DAYS 01–30","DISCOVER","15–20 operator and buyer conversations\n2–3 organisations\nMap real measurement + handover routines",C["green"]),
    ("DAYS 31–60","SHADOW","1–2 partner sites\nUse existing instrument / meter data\nRun alongside current procedures",C["teal"]),
    ("DAYS 61–90","DECIDE","Test ₹199 / ₹299 / ₹499\nMeasure completeness, workflow adoption and support effort\nWritten go / no-go",C["amber"])
]
for i,(period,title,body,ac) in enumerate(phases):
    x=0.86+i*4.08
    pill(sl,period,x+0.03,2.55,1.72,C["sage"],C["forest"])
    rect(sl,x,3.05,3.62,2.2,C["white"],C["line"])
    rect(sl,x,3.05,3.62,0.055,ac,radius=0)
    txt(sl,title,x+0.22,3.35,3.1,0.38,17,C["ink"],True)
    txt(sl,body,x+0.22,3.95,3.15,1.0,9.4,C["muted"])
    if i<2: connector(sl,x+3.7,4.11,x+4.0,4.11,C["amber"],2)
rect(sl,0.89,5.75,11.45,0.68,C["dark"],C["dark"])
txt(sl,"PILOT SCORECARD",1.12,5.97,1.7,0.2,8,C["mint"],True)
txt(sl,"Data provenance · freshness · acknowledgement time · corrective-action record · recovery evidence · handover completion · operator effort · renewal intent",3.0,5.88,8.95,0.37,8.4,C["softwhite"])

# 14 — Evidence maturity
sl = slide_base("13  /  CURRENT EVIDENCE",
                "Software progress is real. Field readiness is not yet proven.",
                "This separation is deliberate: a passing test suite cannot establish probe accuracy, biological benefit or electrical safety.")
cols=[
    ("IMPLEMENTED","Software workflows",[
        "Multi-pond simulator + synthetic scenarios",
        "Role-scoped operations and audit workflows",
        "Manual reading provenance + validation",
        "One read-only YSI ODO/T RTU profile"
    ],C["green"],C["sage"]),
    ("EMULATED","Repeatable demonstrations",[
        "ESP32-S3 compiled firmware profile",
        "Potentiometer as synthetic DO input",
        "GPIO LED as a command indicator",
        "Tinkercad Uno logic reference (project URL supplied)"
    ],C["amber"],C["amberbg"]),
    ("NOT VERIFIED","Required before deployment",[
        "Physical probe accuracy / calibration",
        "Independent relay feedback / motor safety",
        "Supervised farm pilot and user adoption",
        "Savings, fish survival, revenue or retention"
    ],C["red"],C["redbg"])
]
for i,(tag,title,items,ac,bg) in enumerate(cols):
    x=0.83+i*4.12
    rect(sl,x,2.45,3.7,3.75,C["white"],C["line"])
    rect(sl,x,2.45,3.7,0.08,ac,radius=0)
    pill(sl,tag,x+0.22,2.72,1.72,bg,ac)
    txt(sl,title,x+0.22,3.2,3.22,0.32,14,C["ink"],True)
    for j,item in enumerate(items):
        y=3.82+j*0.52
        circle(sl,x+0.25,y+0.05,0.11,fill=ac)
        txt(sl,item,x+0.48,y,2.95,0.38,8.35,C["muted"])
txt(sl,"Production actuation is disabled by default. No field outcomes or customer traction claims are being made.",0.92,6.47,11.3,0.23,9,C["red"],True)

# 15 — Ask
sl = prs.slides.add_slide(blank)
sl.background.fill.solid(); sl.background.fill.fore_color.rgb = rgb(C["dark"])
rect(sl,0,0,0.075,H,C["amber"],radius=0)
pill(sl,"THE ASK  /  NEXT PROOF POINT",0.84,0.78,2.7,C["dark2"],C["mint"])
txt(sl,"Give us two sites.\nWe'll validate the workflow.",0.86,1.53,8.7,1.56,32,C["softwhite"],True)
ask = [
    ("02","DESIGN-PARTNER SITES","A hatchery or fish-farm team willing to shadow a read-only workflow."),
    ("15–20","OPERATOR + BUYER TALKS","Access to real pond routines, constraints and purchase decision-makers."),
    ("01","EXISTING INSTRUMENT PATH","Permission to compare exported meter readings with the PondIQ record."),
    ("01","AQUACULTURE MENTOR","Review species/site thresholds, pilot protocol and safety boundaries.")
]
for i,(num,title,body) in enumerate(ask):
    y=3.5+i*0.68
    txt(sl,num,0.98,y,0.68,0.26,12,C["amber"],True)
    txt(sl,title,1.86,y,2.65,0.22,8.6,C["mint"],True)
    txt(sl,body,4.58,y-0.01,5.3,0.34,8.5,"D2DED4")
rect(sl,10.15,3.46,2.12,2.15,C["dark2"],"315C45")
txt(sl,"NEXT MILESTONE",10.37,3.75,1.72,0.24,8,C["mint"],True,align=PP_ALIGN.CENTER)
txt(sl,"Supervised\nread-only\npilot",10.34,4.2,1.78,0.94,18,C["softwhite"],True,align=PP_ALIGN.CENTER)
txt(sl,"PondIQ",0.93,6.43,2.3,0.44,24,C["mint"],True)
txt(sl,"From pond reading to accountable response.",3.02,6.52,6.0,0.24,10,"B8CABE")
add_footer(sl,15,dark=True)

# 16 — Source appendix
sl = slide_base("APPENDIX  /  SOURCES & DISCLOSURE",
                "What supports the claims in this pitch.",
                "Desk research and repository evidence. No customer interview, endorsement, paying pilot or field outcome is represented as completed.")
sources=[
    ("LOCAL FISHERIES CONTEXT","NABARD · Mysuru District Potential Linked Credit Plan 2026–27 · Fisheries pp. 77–78","https://www.nabard.org/auth/writereaddata/tender/pub_0601260543582028.pdf"),
    ("COMPETITIVE CATEGORY","AIOTA · Fish Pond Monitoring System  |  BudMore · Water Quality Monitor  |  Eruvaka · PondGuard","aiota.tech  ·  budmore.com  ·  eruvaka.com"),
    ("HARDWARE SIMULATORS","Wokwi · ESP32-S3 firmware circuit  |  Tinkercad Circuits · Arduino Uno logic reference","wokwi.com  ·  tinkercad.com/things/bd10jqiOdhh"),
    ("PROJECT EVIDENCE","PondIQ source, test suite, release-gates register and reproducible synthetic demo","github.com/PSP-YN/PondIQ  ·  docs/product/release-gates.md")
]
for i,(tag,desc,link) in enumerate(sources):
    y=2.46+i*0.88
    txt(sl,tag,0.95,y,2.38,0.24,8,C["green"],True)
    txt(sl,desc,3.2,y,8.95,0.25,8.8,C["ink"],True)
    txt(sl,link,3.2,y+0.32,8.9,0.2,7.4,C["muted"])
rect(sl,0.91,6.18,11.48,0.58,C["amberbg"],"E8D8B2")
txt(sl,"Disclosure",1.11,6.37,1.1,0.18,8,C["amber"],True)
txt(sl,"PondIQ is an engineering prototype / pre-pilot. Synthetic values and emulated GPIO behavior are demonstrations, not field measurements.",2.36,6.30,9.65,0.32,8.4,C["ink"],True)


# 17 — Demo access / clickable project links
sl = prs.slides.add_slide(blank)
sl.background.fill.solid(); sl.background.fill.fore_color.rgb = rgb(C["dark"])
rect(sl,0,0,0.075,H,C["amber"],radius=0)
pill(sl,"LIVE DEMO  /  PROJECT ACCESS",0.84,0.62,2.85,C["dark2"],C["mint"])
txt(sl,"Inspect the product,\nnot just the slides.",0.86,1.16,7.8,1.12,29,C["softwhite"],True)
txt(sl,"All links open the corresponding public demo or the Tinkercad project URL supplied for this presentation.",0.9,2.48,10.9,0.32,10,"B8CABE")
links = [
    ("01","PONDIQ WEBSITE","Product scope, workflow and project overview.","https://pondiq.vercel.app/",C["green"]),
    ("02","INTERACTIVE SIMULATOR","Run synthetic pond scenarios and inspect risk decisions.","https://pondiq.vercel.app/simulator/",C["teal"]),
    ("03","HARDWARE LAB","Inspect ESP32-S3 emulator controls and wiring notes.","https://pondiq.vercel.app/hardware/",C["amber"]),
    ("04","TINKERCAD CIRCUIT","User-provided Arduino Uno logic project. Editor contents not independently verified in this session.","https://www.tinkercad.com/things/bd10jqiOdhh/editel?returnTo=%2Fdashboard",C["red"])
]
for i,(num,title,body,url,ac) in enumerate(links):
    x=0.88+(i%2)*6.12; y=3.12+(i//2)*1.48
    rect(sl,x,y,5.62,1.18,C["dark2"],"315C45")
    circle(sl,x+0.22,y+0.24,0.42,fill=ac)
    txt(sl,num,x+0.22,y+0.36,0.42,0.14,7.5,C["white"],True,align=PP_ALIGN.CENTER)
    txt(sl,title,x+0.82,y+0.18,4.35,0.22,9.5,C["mint"],True)
    txt(sl,body,x+0.82,y+0.48,4.35,0.32,8.0,"D4E0D6")
    linkshape=txt(sl,"OPEN LINK  ↗",x+0.82,y+0.86,2.1,0.18,7.6,C["amber"],True)
    try:
        linkshape.click_action.hyperlink.address=url
        run=linkshape.text_frame.paragraphs[0].runs[0]
        run.font.color.rgb=rgb(C["amber"])
        run.font.underline=False
        run.font.bold=True
    except Exception: pass
add_footer(sl,17,dark=True,label="PONDIQ  /  DEMO ACCESS")

# Set document metadata.
prs.core_properties.title = "PondIQ — Aquaculture Operations & Response Assurance | Mysuru Hackathon"
prs.core_properties.subject = "Evidence-led product, software demo, hardware simulation boundaries and 90-day validation plan"
prs.core_properties.author = "PondIQ"
prs.core_properties.keywords = "PondIQ, aquaculture, dissolved oxygen, hatchery, Mysuru, read-only pilot"
prs.core_properties.comments = "User supplied Tinkercad project URL; editor contents not independently inspected. Synthetic demos only; no physical probe, relay, motor or aerator is connected."
prs.save(OUT)
print(f"Created {OUT} | slides={len(prs.slides)} | size={OUT.stat().st_size:,} bytes")
