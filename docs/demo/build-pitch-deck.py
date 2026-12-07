from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
import subprocess, shutil

ROOT=Path(__file__).resolve().parents[2]
DEMO=ROOT/"docs/demo"
ASSETS=DEMO/"presentation-assets"
OUT=DEMO/"PondIQ-Mysuru-Hackathon-Pitch.pptx"
W,H=13.333,7.5
C={
 "bg":"071C20","bg2":"0C2A30","panel":"12363D","panel2":"19464D",
 "line":"315B60","ink":"F1F6F3","muted":"A9C0BC","amber":"E6B45B",
 "mint":"55D0B8","red":"E98D74","deep":"041115","pale":"EAF1ED"
}
FONT="DejaVu Sans"
prs=Presentation()
prs.slide_width=Inches(W); prs.slide_height=Inches(H)
blank=prs.slide_layouts[6]

def col(v): return RGBColor.from_string(v)
def shape(slide,x,y,w,h,fill=None,line=None,radius=True,trans=0):
    sh=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
        Inches(x),Inches(y),Inches(w),Inches(h))
    if fill:
        sh.fill.solid(); sh.fill.fore_color.rgb=col(fill); sh.fill.transparency=trans
    else: sh.fill.background()
    if line: sh.line.color.rgb=col(line); sh.line.width=Pt(0.8)
    else: sh.line.fill.background()
    if radius:
        try: sh.adjustments[0]=0.08
        except Exception: pass
    return sh
def txt(slide,s,x,y,w,h,size=14,color=None,bold=False,align=PP_ALIGN.LEFT,
        valign=MSO_ANCHOR.TOP,margin=0.03,italic=False):
    box=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
    tf=box.text_frame; tf.clear(); tf.word_wrap=True
    tf.margin_left=tf.margin_right=Inches(margin)
    tf.margin_top=tf.margin_bottom=Inches(margin)
    tf.vertical_anchor=valign
    for i,line in enumerate(str(s).split("\n")):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.alignment=align; p.space_after=Pt(3)
        r=p.add_run(); r.text=line
        r.font.name=FONT; r.font.size=Pt(size); r.font.bold=bold; r.font.italic=italic
        r.font.color.rgb=col(color or C["ink"])
    return box
def pill(slide,s,x,y,w,fill=None,fg=None):
    shape(slide,x,y,w,0.30,fill or C["panel2"],radius=True)
    txt(slide,s.upper(),x+0.10,y+0.035,w-0.2,0.20,8.2,fg or C["amber"],True,valign=MSO_ANCHOR.MIDDLE)
def line(slide,x1,y1,x2,y2,color=None,width=1.2,arrow=False):
    sh=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Inches(x1),Inches(y1),Inches(x2),Inches(y2))
    sh.line.color.rgb=col(color or C["line"]); sh.line.width=Pt(width)
    if arrow: sh.line.end_arrowhead=True
    return sh
def base(section,title,subtitle):
    sl=prs.slides.add_slide(blank)
    sl.background.fill.solid(); sl.background.fill.fore_color.rgb=col(C["bg"])
    shape(sl,0,0,0.065,H,C["amber"],radius=False)
    pill(sl,section,0.72,0.38,2.55)
    txt(sl,title,0.75,0.88,11.9,0.68,27,C["ink"],True)
    txt(sl,subtitle,0.78,1.56,11.6,0.55,10.5,C["muted"])
    line(sl,0.75,7.05,12.62,7.05,C["line"],0.8)
    txt(sl,"PONDPROOF / PONDIQ  •  MYSURU VALIDATION EDITION  •  08 DEC 2026",0.78,7.13,8.8,0.18,6.7,C["muted"])
    txt(sl,f"{len(prs.slides):02d}",12.0,7.10,0.4,0.2,8,C["amber"],True,PP_ALIGN.RIGHT)
    return sl
def card(sl,x,y,w,h,title,body,accent=None,ts=13,bs=9.3,fill=None):
    shape(sl,x+0.05,y+0.07,w,h,C["deep"])
    shape(sl,x,y,w,h,fill or C["panel"],C["line"])
    shape(sl,x,y,0.055,h,accent or C["amber"],radius=False)
    txt(sl,title,x+0.20,y+0.16,w-0.38,0.36,ts,C["ink"],True)
    txt(sl,body,x+0.20,y+0.62,w-0.38,h-0.72,bs,C["muted"])
def stat(sl,x,y,w,h,value,label,accent=None):
    shape(sl,x+0.05,y+0.07,w,h,C["deep"])
    shape(sl,x,y,w,h,C["panel"],C["line"])
    txt(sl,value,x+0.18,y+0.18,w-0.36,0.56,27,accent or C["amber"],True)
    txt(sl,label,x+0.20,y+0.83,w-0.4,h-0.9,8.8,C["muted"])
def picture(sl,path,x,y,w,h):
    path=Path(path)
    if path.exists():
        pic=sl.shapes.add_picture(str(path),Inches(x),Inches(y),width=Inches(w),height=Inches(h))
        border=sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
        border.fill.background(); border.line.color.rgb=col(C["line"]); border.line.width=Pt(1.1)
        return pic
    shape(sl,x,y,w,h,C["panel"],C["line"])
    txt(sl,"SCREENSHOT NOT AVAILABLE",x+0.2,y+h/2-0.1,w-0.4,0.25,9,C["muted"],True,PP_ALIGN.CENTER)
def bullets(sl,items,x,y,w,spacing=0.55,fs=10):
    for i,item in enumerate(items):
        yy=y+i*spacing
        shape(sl,x,yy+0.09,0.08,0.08,C["amber"],radius=True)
        txt(sl,item,x+0.20,yy,w-0.2,spacing-0.03,fs,C["muted"])

# 01 cover
s=prs.slides.add_slide(blank); s.background.fill.solid(); s.background.fill.fore_color.rgb=col(C["bg"])
shape(s,0,0,0.065,H,C["amber"],radius=False)
for x,y,d,c in [(9.3,0.35,3.4,C["line"]),(9.75,0.8,2.5,C["panel2"]),(10.2,1.25,1.6,C["amber"])]:
    o=s.shapes.add_shape(MSO_SHAPE.OVAL,Inches(x),Inches(y),Inches(d),Inches(d)); o.fill.background(); o.line.color.rgb=col(c); o.line.width=Pt(1.1)
pill(s,"MYSURU / HACKATHON PITCH",0.82,0.65,2.8)
txt(s,"POND\nPROOF",0.82,1.45,6.2,2.25,55,C["ink"],True)
txt(s,"Know the reading.\nUnderstand the risk.\nTrace the response.",0.92,4.00,6.0,1.25,20,C["mint"],True)
txt(s,"A read-only, dissolved-oxygen-first operations layer for freshwater pond teams.",0.95,5.48,5.7,0.65,12,C["muted"])
picture(s,ASSETS/"landing.png",7.45,1.25,5.15,4.8)
pill(s,"ENGINEERING PROTOTYPE • NO PHYSICAL PROBE CONNECTED",0.92,6.50,4.25,C["panel"],C["amber"])
txt(s,"PondIQ • Karnataka • 08 December 2026",0.95,7.12,5.2,0.18,8,C["muted"])
# title transition
s._element.insert(2,parse_xml(f'<p:transition {nsdecls("p")} spd="med"><p:fade/></p:transition>'))

# 02 problem
s=base("01 / PROBLEM","The gap is between the reading and the response.","A number alone does not show whether it is trustworthy, who acted, or whether the pond recovered.")
stages=[("01 / READ","A measurement is taken",C["amber"]),("02 / TRUST?","Method, time and calibration",C["red"]),("03 / RESPOND","Who acknowledged the risk?",C["mint"]),("04 / HAND OVER","What did the next shift inherit?",C["amber"])]
for i,(a,b,c) in enumerate(stages):
    x=0.78+i*3.12; card(s,x,2.65,2.7,2.05,a,b,c,14,10)
    if i<3: line(s,x+2.73,3.70,x+3.0,3.70,C["amber"],1.8,True)
shape(s,0.84,5.25,11.55,0.9,C["bg2"],C["line"])
txt(s,"HYPOTHESIS TO VALIDATE",1.05,5.43,2.25,0.22,8,C["amber"],True)
txt(s,"Manual checks and shift handovers may leave operational blind spots. These are discovery hypotheses—not verified local customer quotes.",3.35,5.35,8.7,0.5,10,C["ink"])

# 03 Mysuru evidence
s=base("02 / LOCAL EVIDENCE","Mysuru is a validation wedge—not proof of demand.","NABARD's Mysuru District Potential Linked Credit Plan 2026–27; several indicators reference FY 2023–24 data.")
stat(s,0.82,2.55,2.65,1.65,"229","fish ponds listed",C["amber"])
stat(s,3.67,2.55,2.65,1.65,"77 ha","pond water-spread area",C["mint"])
stat(s,6.52,2.55,2.65,1.65,"2 / 3 / 6","hatcheries / seed farms / rearing centres",C["amber"])
stat(s,9.37,2.55,2.65,1.65,"7,047","fisheries families; not all pond farmers",C["red"])
txt(s,"Start with active pond operators, hatcheries, seed-rearing centres and fish producer groups.",0.95,4.75,11.2,0.40,16,C["ink"],True)
txt(s,"Source: NABARD, Mysuru District Potential Linked Credit Plan 2026–27, Fisheries pp. 77–78. This is not a live census or a customer list.",0.98,5.55,11.1,0.40,8.7,C["muted"])
txt(s,"Outreach routes to verify: District Fisheries Office • Mysore Fish FPCL • Matsyagiri FPCL • Sri Mathsya Siri Fish FPCL.",0.98,6.08,11.1,0.35,9,C["muted"])

# 04 roles
s=base("03 / CUSTOMER","Design for the operator. Sell to the organisation.","The daily user and the economic buyer can be different people.")
card(s,0.82,2.5,3.65,2.4,"POND OPERATOR","Record field readings. Acknowledge an alert. Document what was actually done.",C["mint"],15,10)
card(s,4.84,2.5,3.65,2.4,"HATCHERY MANAGER","Prioritise ponds, review data quality, incidents and shift handovers.",C["amber"],15,10)
card(s,8.86,2.5,3.65,2.4,"FPO / COOPERATIVE","Coordinate field visits, operator training and shared reporting.",C["red"],15,10)
txt(s,"Buyer / approver: farm owner, hatchery owner, FPO board or an institutional programme lead.",0.94,5.45,11.2,0.45,14,C["ink"],True)
txt(s,"No named customer, endorsement, private WhatsApp group or willingness-to-pay response has been verified.",0.97,6.05,11.2,0.35,8.8,C["muted"])

# 05 workflow
s=base("04 / PRODUCT","A complete operational chain—not just another dashboard.","Each state leaves an attributable record for the next shift.")
flow=[("OBSERVE","Reading + time"),("VALIDATE","Freshness + method"),("PRIORITISE","Farm thresholds"),("ACKNOWLEDGE","Named operator"),("RESPOND","Corrective action"),("VERIFY","Later valid reading"),("HANDOVER","Next shift")]
for i,(a,b) in enumerate(flow):
    x=0.46+i*1.82; card(s,x,2.72,1.55,1.82,a,b,[C["mint"],C["amber"],C["red"],C["mint"],C["amber"],C["red"],C["mint"]][i],9.8,8.2)
    if i<6: line(s,x+1.57,3.62,x+1.78,3.62,C["amber"],1.4,True)
pill(s,"CURRENT RELEASE: READ-ONLY",0.9,5.25,2.55,C["panel"],C["amber"])
txt(s,"No autonomous aerator switching. A software command is never proof of physical operation.",3.75,5.28,8.4,0.35,10,C["ink"],True)

# 06 landing
s=base("05 / WEBSITE","Users can understand the scope before signing in.","The landing page now explains the read-only proposition, Mysuru context and pilot enquiry.")
picture(s,ASSETS/"landing.png",0.82,2.3,7.6,4.25)
card(s,8.72,2.42,3.55,1.12,"PUBLIC OVERVIEW","Clear use case and limitations.",C["mint"],12,8.5)
card(s,8.72,3.88,3.55,1.12,"LOCAL CONTEXT","District figures with source caveats.",C["amber"],12,8.5)
card(s,8.72,5.34,3.55,1.12,"PILOT ENQUIRY","Consent and one-time deletion token.",C["red"],12,8.5)

# 07 manual entry
s=base("06 / OPERATOR UX","Use the instrument the farm already trusts.","Manual readings are operator-reported—not probe-verified.")
shape(s,0.9,2.25,5.6,3.85,C["panel"],C["line"])
pill(s,"OPERATOR-REPORTED",1.15,2.52,2.1,C["panel2"],C["amber"])
txt(s,"Record a field reading",1.18,3.02,4.9,0.4,18,C["ink"],True)
txt(s,"Dissolved oxygen (mg/L)",1.2,3.62,2.35,0.22,9,C["muted"])
shape(s,1.2,3.93,2.3,0.56,C["bg2"],C["line"])
txt(s,"6.35",1.42,4.05,1.7,0.25,18,C["mint"],True)
txt(s,"Measurement method",3.8,3.62,1.7,0.22,9,C["muted"])
shape(s,3.8,3.93,2.25,0.56,C["bg2"],C["line"])
txt(s,"Handheld DO meter",3.93,4.09,1.95,0.18,8,C["ink"])
txt(s,"Example only — not an actual farm reading.",1.2,5.55,4.8,0.25,8,C["amber"],True)
card(s,6.92,2.42,5.08,1.0,"PROVENANCE","Method, observed time, operator ID and note are recorded.",C["mint"],12,8.5)
card(s,6.92,3.76,5.08,1.0,"QUALITY","LIVE_UNVERIFIED; calibration remains UNKNOWN without evidence.",C["amber"],12,8.5)
card(s,6.92,5.10,5.08,1.0,"SAFETY","This entry cannot change equipment mode, commands or runtime.",C["red"],12,8.5)

# 08 simulator
s=base("07 / DIGITAL TWIN","Five ponds. Repeatable faults. Visible consequences.","The browser simulator models overfeed, aerator failure, stale telemetry and sensor drift.")
picture(s,ASSETS/"simulator.png",0.82,2.3,7.55,4.2)
card(s,8.68,2.43,3.62,0.93,"OVERFEED LOAD","Synthetic oxygen-demand increase.",C["amber"],11,8.2)
card(s,8.68,3.60,3.62,0.93,"AERATOR FAILURE","Command and simulated effect are separated.",C["red"],11,8.2)
card(s,8.68,4.77,3.62,0.93,"STALE / DRIFT","Telemetry validity is visible to the operator.",C["mint"],11,8.2)
txt(s,"Every simulator value is synthetic.",8.83,6.0,3.3,0.25,8,C["muted"])

# 09 emulator
s=base("08 / HARDWARE SIMULATION","Compiled ESP32-S3 firmware runs in Espressif's emulator.","A potentiometer supplies a synthetic DO signal; an LED observes a GPIO command.")
picture(s,ASSETS/"hardware.png",0.82,2.3,7.5,4.25)
card(s,8.68,2.4,3.65,0.95,"LOW DO · 1.8 mg/L","Virtual input → command LED ON.",C["amber"],11,8.2)
card(s,8.68,3.58,3.65,0.95,"SENSOR FAULT","Firmware holds the prior command.",C["red"],11,8.2)
card(s,8.68,4.76,3.65,0.95,"RECOVERY · 7.2 mg/L","Virtual input → command LED OFF.",C["mint"],11,8.2)
txt(s,"No probe, relay, motor, mains or pond aerator is connected.",8.82,6.05,3.4,0.38,8,C["muted"])

# 10 architecture
s=base("09 / ARCHITECTURE","Three data origins. One tenant-scoped audit trail.","Manual, vendor and emulator data remain separately labelled.")
card(s,0.72,2.5,2.12,1.05,"MANUAL","Operator + method",C["amber"],11,8.3)
card(s,0.72,3.92,2.12,1.05,"VENDOR","Approved read-only",C["mint"],11,8.3)
card(s,0.72,5.34,2.12,1.05,"EMULATOR","Synthetic only",C["red"],11,8.3)
card(s,3.66,3.45,2.5,1.75,"PONDIQ API","Tenant + role checks\nFreshness + quality\nRead-only ingest",C["amber"],13,9)
card(s,7.02,2.5,2.3,1.1,"STORE","Readings + audit",C["mint"],11,8.3)
card(s,7.02,4.55,2.3,1.1,"WORKFLOW","Acknowledge + verify",C["amber"],11,8.3)
card(s,10.22,3.45,2.35,1.75,"USER APP","Pond overview\nOperator actions\nHandover + reports",C["red"],13,9)
line(s,2.86,3.0,3.66,3.85,C["amber"],1.4,True)
line(s,2.86,4.44,3.66,4.25,C["mint"],1.4,True)
line(s,2.86,5.86,3.66,4.82,C["red"],1.4,True)
line(s,6.16,3.8,7.02,3.05,C["amber"],1.4,True)
line(s,6.16,4.85,7.02,5.05,C["amber"],1.4,True)
line(s,9.32,3.05,10.22,4.0,C["mint"],1.4,True)
line(s,9.32,5.05,10.22,4.65,C["amber"],1.4,True)
txt(s,"No telemetry source in this release operates physical aerator hardware.",3.7,5.8,8.7,0.3,9,C["amber"],True)

# 11 alternatives
s=base("10 / ALTERNATIVES","Sensors and controllers already exist.","PondIQ should compete on incident response and handover—not claim to be first.")
headers=[("ALTERNATIVE",0.98),("STRENGTH",3.35),("PONDIQ ANGLE TO TEST",7.45)]
for h,x in headers: txt(s,h,x,2.42,3.5,0.25,8,C["amber"],True)
rows=[
("Handheld DO meter","Direct periodic measurement","Preserve method, time, operator and incident trail"),
("Spreadsheet / WhatsApp","Familiar, low-friction","Structured response and shift handover"),
("Aquaculture automation vendors","Integrated monitoring / control","Vendor-neutral workflow; adapters need validation")]
for i,row in enumerate(rows):
    yy=2.88+i*1.0; shape(s,0.82,yy,11.65,0.78,C["panel"] if i%2==0 else C["bg2"],C["line"])
    txt(s,row[0],1.02,yy+0.17,2.15,0.40,9.3,C["ink"],True)
    txt(s,row[1],3.35,yy+0.17,3.6,0.42,9,C["muted"])
    txt(s,row[2],7.45,yy+0.17,4.75,0.42,9,C["mint"])
txt(s,"Desk research only; vendor descriptions are not independent product benchmarks.",0.98,6.1,11.1,0.3,8.3,C["muted"])

# 12 hardware economics
s=base("11 / HARDWARE ECONOMICS","The probe—not the ESP32—dominates the bill.","Public India listing snapshots checked 7 December 2026; exact price and availability vary. DFRobot is galvanic, not optical.")
stat(s,0.88,2.55,3.62,1.72,"₹16,148","DFRobot SEN0237-A galvanic kit • DigiKey India",C["amber"])
stat(s,4.85,2.55,3.62,1.72,"₹2.56 lakh","YSI ODO/T probe • 1 m cable",C["mint"])
stat(s,8.82,2.55,3.62,1.72,"₹4.17 lakh","YSI ODO/CT + conductivity • 1 m",C["red"])
shape(s,0.92,4.82,11.45,0.95,C["bg2"],C["line"])
txt(s,"NOT INCLUDED",1.12,5.12,1.55,0.22,8,C["amber"],True)
txt(s,"Controller • isolated analogue front-end • enclosure • power • mounting • fill solution / membrane maintenance • calibration • connectivity • installation • service",2.95,5.03,8.9,0.55,9.3,C["ink"])
txt(s,"Software-first is rational: use a partner's existing calibrated instrument before quoting a physical installation.",1.02,6.05,11.1,0.35,12,C["ink"],True)

# 13 business model + scenario
s=base("12 / BUSINESS MODEL","Charge for the workflow first. Validate the price.","₹299 per pond per month is a hypothesis for price testing—not a published rate.")
card(s,0.82,2.45,3.55,1.8,"FARM PLAN","Per-pond subscription for operations records, alerts and reporting.",C["mint"],14,9.5)
card(s,4.88,2.45,3.55,1.8,"FPO / GROUP","Annual group plan + onboarding + operator training.",C["amber"],14,9.5)
card(s,8.94,2.45,3.55,1.8,"INTEGRATION","Paid setup through approved instrument / gateway partners.",C["red"],14,9.5)
txt(s,"Illustrative ARR at ₹299 / pond / month",0.95,4.75,5.4,0.3,12,C["ink"],True)
scenario=[("23 ponds","₹82,524"),("57 ponds","₹2.05 lakh"),("115 ponds","₹4.13 lakh"),("229 ponds","₹8.22 lakh")]
for i,(n,v) in enumerate(scenario):
    x=0.98+i*2.9
    shape(s,x,5.24,2.55,0.92,C["panel"],C["line"])
    txt(s,n,x+0.12,5.35,1.05,0.18,8.2,C["muted"],True)
    txt(s,v,x+0.12,5.62,2.2,0.28,13,C["amber"],True)
txt(s,"229 ponds is a discovery ceiling—not customers or TAM. Revenue arithmetic excludes support, travel, tax, hosting and acquisition.",0.98,6.42,11.3,0.28,8,C["muted"])

# 14 GTM
s=base("13 / GO-TO-MARKET","Earn two design partners before scaling.","A 90-day discovery and shadow-pilot programme.")
for i,(date,head,body) in enumerate([
("DAYS 1–30","DISCOVER","15–20 interviews\n2–3 organisations\nMap reading + handover"),
("DAYS 31–60","SHADOW","1–2 read-only sites\nExisting meter data\nWeekly operator review"),
("DAYS 61–90","DECIDE","Price test ₹199 / ₹299 / ₹499\nMeasure support burden\nWritten continuation decision")]):
    x=0.82+i*4.08
    pill(s,date,x+0.08,2.42,1.65,C["panel2"],C["amber"])
    card(s,x,2.95,3.6,2.35,head,body,[C["mint"],C["amber"],C["red"]][i],16,10)
    if i<2: line(s,x+3.63,4.1,x+4.0,4.1,C["amber"],1.8,True)
txt(s,"Channels: District Fisheries Office • Mysuru FPOs • hatcheries / seed farms • KVK / university extension.",0.97,5.85,11.1,0.35,9,C["muted"])

# 15 impact
s=base("14 / IMPACT","Measure the behaviours that could create impact.","SDG alignment is intended contribution, not a measured result.")
sdgs=[("SDG 02","Food-system resilience",C["mint"]),("SDG 08","Operator accountability",C["amber"]),("SDG 09","Interoperable infrastructure",C["red"]),("SDG 12","Responsible production",C["mint"]),("SDG 14","Aquatic ecosystem care",C["amber"])]
for i,(a,b,c) in enumerate(sdgs):
    x=0.82+(i%3)*4.08; y=2.45+(i//3)*1.55
    card(s,x,y,3.6,1.2,a,b,c,12,8.5)
shape(s,0.88,5.75,11.52,0.78,C["bg2"],C["line"])
txt(s,"Pilot metrics: provenance completeness • acknowledgement time • action records • recovery evidence • handover completion • operator time • renewal intent",1.08,5.95,11.1,0.35,9,C["ink"])

# 16 hardware sequence
s=base("15 / WHY NO PHYSICAL UNIT","A microcontroller is not a calibrated DO system.","The team has no physical probe or partner installation validated at this stage.")
card(s,0.82,2.45,3.65,2.2,"MEASUREMENT","Calibration, temperature compensation, cleaning, cable and service need a selected probe.",C["amber"],14,9.5)
card(s,4.84,2.45,3.65,2.2,"ELECTRICAL SAFETY","Isolation, protection, grounding, weather enclosure, manual override and qualified review.",C["red"],14,9.5)
card(s,8.86,2.45,3.65,2.2,"FIELD EVIDENCE","Partner site, baseline, shadow mode, documented acceptance and independent commissioning.",C["mint"],14,9.5)
txt(s,"SOFTWARE → READ-ONLY PARTNER INSTRUMENT → BENCH-TESTED GATEWAY → SUPERVISED SITE PILOT",0.96,5.25,11.2,0.45,12,C["ink"],True,PP_ALIGN.CENTER)
txt(s,"No probe accuracy, relay, motor, aerator actuation, fish-survival improvement or energy savings have been verified.",0.98,6.03,11.2,0.35,8.8,C["amber"],True,PP_ALIGN.CENTER)

# 17 close / ask
s=prs.slides.add_slide(blank); s.background.fill.solid(); s.background.fill.fore_color.rgb=col(C["bg"])
shape(s,0,0,0.065,H,C["amber"],radius=False)
pill(s,"THE ASK",0.9,0.82,1.1)
txt(s,"Give us two ponds.\nWe'll prove the workflow.",0.92,1.65,9.5,1.55,34,C["ink"],True)
bullets(s,[
 "2 design-partner sites or hatchery teams",
 "15–20 operator and buyer interviews",
 "Access to existing DO readings or meter exports",
 "A fisheries / aquaculture mentor for threshold review"
],1.04,4.0,8.2,0.62,12)
picture(s,ASSETS/"simulator.png",9.38,2.35,3.1,2.75)
txt(s,"PONDPROOF BY PONDIQ",1.03,6.75,4.0,0.32,17,C["mint"],True)
txt(s,"OBSERVE  /  VALIDATE  /  RESPOND  /  VERIFY",1.05,7.12,5.2,0.18,8,C["amber"],True)
txt(s,"17",12.05,7.1,0.4,0.2,8,C["amber"],True,PP_ALIGN.RIGHT)

# Apply simple cinematic slide transitions.
transitions=["fade","push","wipe","fade","push","fade","wipe","push","fade","wipe","fade","push","fade","wipe","push","fade","fade"]
for i,sl in enumerate(prs.slides):
    if not any(c.tag.endswith("}transition") for c in sl._element):
        kind=transitions[i] if i<len(transitions) else "fade"
        child=f'<p:{kind}/>' if kind=="fade" else f'<p:{kind} dir="l"/>'
        sl._element.insert(2,parse_xml(f'<p:transition {nsdecls("p")} spd="med" advClick="1">{child}</p:transition>'))

prs.core_properties.title="PondProof by PondIQ — Mysuru Hackathon Pitch"
prs.core_properties.subject="Evidence-led, read-only aquaculture operations workflow and 90-day pilot"
prs.core_properties.author="PondIQ"
prs.core_properties.comments="Screenshots and emulator data are synthetic demonstrations. No physical probe or aerator is connected."
prs.save(OUT)
print(f"Created {OUT} — {len(prs.slides)} slides, {OUT.stat().st_size:,} bytes")
