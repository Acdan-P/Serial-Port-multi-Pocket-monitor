from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


OUT_PATH = r"D:\pockets\PocketMon_v41_OnePage_CN_EN.docx"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_page_layout(section):
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.4)
    section.bottom_margin = Cm(1.4)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)


def add_run(paragraph, text, size=10.5, bold=False, color=None):
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor(*color)
    run.font.name = "Arial"
    r = run._element
    r.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    return run


def add_bullet(cell, text, size=10):
    p = cell.add_paragraph(style=None)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.left_indent = Cm(0.1)
    add_run(p, u"\u2022 " + text, size=size)


def add_section_title(cell, title, fill):
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(3)
    add_run(p, title, size=11.5, bold=True, color=(255, 255, 255))
    set_cell_shading(cell, fill)


doc = Document()
section = doc.sections[0]
set_page_layout(section)

style = doc.styles["Normal"]
style.font.name = "Arial"
style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
style.font.size = Pt(10)

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(4)
add_run(title, "PocketMon v4.1", size=18, bold=True, color=(28, 61, 90))

subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
subtitle.paragraph_format.space_after = Pt(8)
add_run(subtitle, "One-Page Feature Introduction | 中英文一页版功能介绍", size=10.5, color=(90, 90, 90))

intro = doc.add_table(rows=1, cols=1)
intro.alignment = WD_TABLE_ALIGNMENT.CENTER
intro.autofit = True
cell = intro.cell(0, 0)
cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
set_cell_shading(cell, "EAF2F8")
p = cell.paragraphs[0]
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(0)
add_run(
    p,
    "PocketMon v4.1 is a stable multi-port Pocket monitoring solution for serial acquisition, "
    "real-time visualization, algorithm judgment, and data export. "
    "PocketMon v4.1 是面向实际检测流程的稳定版多串口监测软件，适用于数据接收、实时显示、结果判断和导出归档。",
    size=10.5,
)

doc.add_paragraph()

table = doc.add_table(rows=1, cols=2)
table.alignment = WD_TABLE_ALIGNMENT.CENTER
table.autofit = True
for row in table.rows:
    row.cells[0].width = Cm(8.8)
    row.cells[1].width = Cm(8.8)

left = table.cell(0, 0)
right = table.cell(0, 1)
left.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
right.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP

add_section_title(left, "中文简介", "5B8DB8")
p = left.add_paragraph()
p.paragraph_format.space_after = Pt(3)
add_run(p, "PocketMon v4.1 面向多设备并行检测场景，强调稳定运行、清晰显示和统一操作逻辑。", size=10.5)
add_bullet(left, "支持多串口扫描、激活、连接和批量管理")
add_bullet(left, "实时显示左右双通道曲线，并同步运行 V1 / V2 / V4.2")
add_bullet(left, "接收到有效数据后自动锁定窗口，降低误操作风险")
add_bullet(left, "清除后作为全新会话重新开始，时间轴从 0.1 min 重新计时")
add_bullet(left, "支持单窗口和批量数据导出，便于复核与归档")

p = left.add_paragraph()
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.space_after = Pt(2)
add_run(p, "典型应用", size=10.5, bold=True, color=(28, 61, 90))
add_bullet(left, "多设备并行测试")
add_bullet(left, "Pocket 设备现场监测")
add_bullet(left, "实验过程趋势观察与结果留档")

add_section_title(right, "English Summary", "4F7D57")
p = right.add_paragraph()
p.paragraph_format.space_after = Pt(3)
add_run(p, "PocketMon v4.1 is designed for practical multi-device Pocket workflows with stable acquisition, clear visualization, and consistent operation.", size=10.5)
add_bullet(right, "Supports multi-port scanning, activation, connection, and batch actions")
add_bullet(right, "Displays real-time dual-channel curves with parallel V1 / V2 / V4.2 results")
add_bullet(right, "Automatically locks a window after valid data is received")
add_bullet(right, "After clearing, the session restarts from 0.1 min with synchronized reset logic")
add_bullet(right, "Supports both single-window export and batch export for review and archiving")

p = right.add_paragraph()
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.space_after = Pt(2)
add_run(p, "Typical Applications", size=10.5, bold=True, color=(28, 61, 90))
add_bullet(right, "Parallel testing of multiple devices")
add_bullet(right, "On-site Pocket device monitoring")
add_bullet(right, "Experiment trend observation and result archiving")

doc.add_paragraph()

footer = doc.add_table(rows=1, cols=1)
footer.alignment = WD_TABLE_ALIGNMENT.CENTER
footer.autofit = True
fcell = footer.cell(0, 0)
set_cell_shading(fcell, "F6F6F6")
fp = fcell.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.paragraph_format.space_after = Pt(0)
add_run(
    fp,
    "Version: v4.1  |  Recommended for external feature introduction and one-page sharing",
    size=9.5,
    color=(100, 100, 100),
)

doc.save(OUT_PATH)
print(OUT_PATH)
