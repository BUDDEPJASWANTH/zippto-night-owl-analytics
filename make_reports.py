from pathlib import Path
import re, pandas as pd
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, LongTable

ROOT=Path(__file__).resolve().parent
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='Small',parent=styles['BodyText'],fontSize=7.2,leading=9,spaceAfter=3))
styles.add(ParagraphStyle(name='Tiny',parent=styles['BodyText'],fontSize=5.8,leading=7,wordWrap='CJK'))
styles.add(ParagraphStyle(name='H1x',parent=styles['Heading1'],fontSize=17,leading=20,spaceBefore=8,spaceAfter=8))
styles.add(ParagraphStyle(name='H2x',parent=styles['Heading2'],fontSize=12,leading=14,spaceBefore=8,spaceAfter=5))
styles.add(ParagraphStyle(name='H3x',parent=styles['Heading3'],fontSize=9.5,leading=11,spaceBefore=6,spaceAfter=3))
styles.add(ParagraphStyle(name='MemoBody',parent=styles['BodyText'],fontSize=8.2,leading=10,spaceAfter=4))

def md_para(s, style='BodyText'):
    s=escape(s)
    s=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',s)
    s=re.sub(r'`(.+?)`',r'<font name="Courier">\1</font>',s)
    return Paragraph(s,styles[style])

def split_md_row(line):
    return [x.strip() for x in line.strip().strip('|').split('|')]

# Parse project report markdown including tables
md=(ROOT/'report'/'project_report.md').read_text()
lines=md.splitlines(); story=[]; i=0
while i<len(lines):
    line=lines[i].strip()
    if not line: i+=1; continue
    if line.startswith('|'):
        rows=[]
        while i<len(lines) and lines[i].strip().startswith('|'):
            row=split_md_row(lines[i])
            if not all(re.fullmatch(r':?-{2,}:?',c.replace(' ','')) for c in row): rows.append(row)
            i+=1
        if rows:
            maxcols=max(len(r) for r in rows)
            data=[]
            for ri,row in enumerate(rows):
                row=row+['']*(maxcols-len(row))
                data.append([Paragraph(escape(c).replace('&lt;','<').replace('&gt;','>'),styles['Tiny']) for c in row])
            widths=[18*mm,42*mm,132*mm] if maxcols==3 else None
            t=LongTable(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
            t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8edf3')),('GRID',(0,0),(-1,-1),0.25,colors.HexColor('#aab4c0')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),3),('RIGHTPADDING',(0,0),(-1,-1),3),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
            story.extend([t,Spacer(1,5)])
        continue
    if line.startswith('# '): story.append(md_para(line[2:],'H1x'))
    elif line.startswith('## '): story.append(md_para(line[3:],'H2x'))
    elif line.startswith('### '): story.append(md_para(line[4:],'H3x'))
    elif line.startswith('- '): story.append(md_para('• '+line[2:],'Small'))
    elif re.match(r'^\d+\. ',line): story.append(md_para(line,'Small'))
    else: story.append(md_para(line,'Small'))
    i+=1

def footer(canvas,doc):
    canvas.saveState(); canvas.setFont('Helvetica',7); canvas.setFillColor(colors.grey)
    canvas.drawString(18*mm,10*mm,'Zippto Night Owl | Analytics project')
    canvas.drawRightString(192*mm,10*mm,f'Page {doc.page}')
    canvas.restoreState()
SimpleDocTemplate(str(ROOT/'report'/'project_report.pdf'),pagesize=A4,rightMargin=14*mm,leftMargin=14*mm,topMargin=14*mm,bottomMargin=16*mm).build(story,onFirstPage=footer,onLaterPages=footer)

# One-page CFO memo, concise layout.
memo_story=[md_para('CFO decision memo — Zippto Night Owl','H1x'),md_para('<b>Decision:</b> Do not expand the free-delivery night offer as currently designed. Keep a controlled night pilot while improving unit economics.','MemoBody')]
memo_story += [md_para('Three pieces of evidence','H2x')]
for txt in [
'1. <b>Night orders lose money:</b> −₹21.52 contribution per order (−₹6.32 lakh total) versus +₹97.17 per day order, after rider, packaging and all fixed night-store costs, including empty store-nights.',
'2. <b>Demand repeats, but conversion lift is not established:</b> night orders are 16.89% of post-launch volume; 85.72% of night customers ordered at least twice. Free delivery increased night orders per assigned user by 14.85% (95% CI +0.067 to +0.126; p&lt;0.001), but conversion was 21.53% vs 21.18% (p=0.377).',
'3. <b>Free delivery hurts margin:</b> margin per assigned user was −₹24.59 vs −₹5.39 (difference −₹19.20; 95% CI −₹20.51 to −₹17.89; p&lt;0.001); AOV was effectively unchanged. The treatment/control frequency gap narrowed to approximately zero by the final observed week.'
]: memo_story.append(md_para(txt,'MemoBody'))
memo_story.append(md_para('Recommended actions','H2x'))
for txt in [
'• Pause broad free-delivery expansion; test minimum basket thresholds, targeted waivers or capped first-night incentives against contribution per assigned user.',
'• Focus cost work on Hyderabad (−₹52.14 per night order) and Gurugram (−₹50.65); Bengaluru is closest to break-even (−₹1.77).',
'• Consolidate low-utilization night stores / nights and right-size rider coverage by hour. Extend the experiment to test whether frequency persists beyond the initial weeks.'
]: memo_story.append(md_para(txt,'MemoBody'))
memo_story.append(md_para('Risks and caveats','H2x'))
for txt in [
'• Conversion was not statistically significant; higher frequency alone does not prove incremental acquisition or durable habit.',
'• Store fixed costs are allocated at city level and include enabled store-nights with no orders; individual store economics may differ.',
'• Contribution follows the supplied cost-sheet revenue formula. Refunds are used in net GMV and refund-rate metrics; the cost sheet does not specify a separate refund adjustment to net revenue.',
'• Four-week forecast is a simple linear extrapolation, not a seasonal or causal forecast.'
]: memo_story.append(md_para(txt,'MemoBody'))
memo_story.append(Spacer(1,3)); memo_story.append(md_para('<b>Bottom line:</b> Night demand shows repeat behavior and a frequency response, but night unit economics are negative and free delivery does not produce a significant conversion gain. Optimize the footprint and incentive design before scaling.','MemoBody'))
SimpleDocTemplate(str(ROOT/'report'/'cfo_memo.pdf'),pagesize=A4,rightMargin=17*mm,leftMargin=17*mm,topMargin=12*mm,bottomMargin=12*mm).build(memo_story)
print('created',ROOT/'report'/'project_report.pdf',ROOT/'report'/'cfo_memo.pdf')
