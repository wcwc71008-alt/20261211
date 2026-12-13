# -*- coding: utf-8 -*-
"""生成示例数据：data/car_info.pdf 和 data/峨眉山讲解词.docx

老师的数据文件还没拿到，这里生成两个同名的示例文件，把周四、周五的流程跑通。
拿到老师的数据后，替换 data 文件夹里的同名文件即可，这个脚本就可以删掉了。

- Word 用 python-docx 生成
- PDF 用电脑自带的 Edge 浏览器把网页打印成 PDF，不用再装别的库
"""
import os
import subprocess
import tempfile
import time

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
os.makedirs(DATA, exist_ok=True)


# ============================ Word：峨眉山讲解词 ============================
WORD_NOTE = (
    "说明：本文件是临时示例数据。拿到老师的数据后，直接替换 data 文件夹里的同名文件即可。"
)
OVERVIEW = [
    "峨眉山位于四川省乐山市境内，地处四川盆地西南边缘，是中国四大佛教名山之一，素有"
    "“峨眉天下秀”的美誉。峨眉山是普贤菩萨的道场，山中寺庙林立，自然风光与佛教文化融为"
    "一体。1996 年，峨眉山与乐山大佛一起被列入《世界遗产名录》。",
    "峨眉山主峰万佛顶海拔 3099 米，金顶海拔 3079 米。山脚与山顶温差很大，盛夏时山下炎热，"
    "山顶清晨却可能需要穿外套。游客常说“一山有四季，十里不同天”，说的就是峨眉山明显的垂直气候。",
    "峨眉山的四大奇观是日出、云海、佛光和圣灯。其中佛光是一种大气光学现象，阳光从人背后"
    "照射过来，在云雾上形成彩色光环，人影映在光环中央，看上去十分神奇。",
]
SPOTS = [
    ("（一）金顶", [
        "金顶是峨眉山的象征，海拔 3079 米。金顶上最引人注目的是十方普贤菩萨金像，通高 48 米。"
        "天气晴朗时，站在金顶可以远眺贡嘎雪山，俯瞰脚下的茫茫云海。",
        "金顶的华藏寺依山而建，金殿、银殿、铜殿在阳光下闪闪发光。很多游客选择住在金顶附近，"
        "第二天一早看日出。",
    ]),
    ("（二）万年寺", [
        "万年寺是峨眉山历史最悠久的寺庙之一，始建于东晋。寺内的无梁砖殿是一座没有梁柱的圆顶"
        "建筑，殿中供奉着北宋铸造的普贤骑象铜像，高 7.85 米，重约 62 吨，是全国重点文物保护单位。",
    ]),
    ("（三）清音阁", [
        "清音阁位于牛心岭下，黑白二水在此汇合，冲击着形如牛心的巨石，水声清脆，所以叫"
        "“双桥清音”，是峨眉山十景之一。这里山清水秀，是登山途中休息的好地方。",
    ]),
    ("（四）生态猴区", [
        "峨眉山的藏酋猴是国家二级保护动物，主要活动在清音阁到洪椿坪一带的生态猴区。它们不怕人，"
        "但会抢游客手里的食物和塑料袋。观看时请不要挑逗、不要投喂，把食物和水瓶收进包里。",
    ]),
]
ROUTES = [
    ("线路", "所需时间", "适合人群"),
    ("全程徒步线：报国寺、清音阁、洪椿坪、洗象池、金顶", "2 天", "体力好的登山爱好者"),
    ("半山车行线：报国寺、万年寺、清音阁、生态猴区", "1 天", "时间紧张的普通游客"),
    ("金顶观光线：雷洞坪、接引殿、金顶", "半天", "想看日出云海的游客"),
]
TICKETS = [
    "旺季（1 月 16 日至 12 月 14 日）门票 160 元，淡季门票 110 元。",
    "景区全年开放，观光车和索道的运营时间会随季节调整，出行前请查询景区公告。",
    "学生、老人、军人等群体凭证件可享受优惠，具体以售票窗口说明为准。",
]
TRAFFIC = [
    "峨眉山站有高铁停靠，从成都东站出发大约一个半小时。到达峨眉山站后，可以换乘公交车或"
    "出租车前往报国寺游客中心，再从游客中心乘坐景区观光车上山。",
    "自驾游客可以把车停在报国寺或黄湾游客中心的停车场。景区内的山路不允许外来车辆通行，"
    "上山需要换乘观光车。",
]
TIPS = [
    "山顶比山脚冷 10 度左右，即使是夏天也要带一件外套。",
    "山路台阶多，请穿防滑的运动鞋，雨后台阶湿滑要格外小心。",
    "遇到猴群不要奔跑、不要尖叫，也不要把食物拿在手上。",
    "山高路远，合理安排时间，天黑前到达住宿地点。",
]


def set_font(style, name="微软雅黑", size=11):
    style.font.name = name
    style.font.size = Pt(size)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), name)


def add_page_field(paragraph):
    """在页脚里插入“当前页码”。"""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)


def mark_new_page(paragraph):
    """在段落开头写入“这一段从新的一页开始”的标记。

    Word 保存过的文件自带这个标记，加载器靠它判断每段在第几页；
    python-docx 生成的文件没有，所以要给紧跟在分页符后面的段落补上。
    """
    marker = OxmlElement("w:lastRenderedPageBreak")
    paragraph.runs[0]._r.insert_element_before(marker, "w:t", "w:br", "w:cr", "w:tab")


def build_word():
    doc = Document()
    for name in ("Normal", "Title", "Heading 1", "Heading 2"):
        set_font(doc.styles[name])

    # 页眉、页脚、页码：加载器会把它们识别成 Header / Footer / PageNumber，后面要过滤掉
    section = doc.sections[0]
    section.header.paragraphs[0].text = "峨眉山景区讲解词 · 示例数据"
    footer = section.footer.paragraphs[0]
    footer.add_run("示例数据，仅供课程练习 · 第 ")
    add_page_field(footer)
    footer.add_run(" 页")

    doc.add_heading("峨眉山讲解词", level=0)
    doc.add_paragraph(WORD_NOTE)
    doc.add_heading("一、峨眉山概览", level=1)
    for text in OVERVIEW:
        doc.add_paragraph(text)
    doc.add_heading("名称由来", level=2)
    doc.add_paragraph(
        "峨眉山的名字来自山形。大峨山和二峨山两山相对，远远望去像一对细长美丽的眉毛，"
        "所以得名“峨眉”。"
    )

    doc.add_page_break()
    mark_new_page(doc.add_heading("二、主要景点", level=1))
    for title, paragraphs in SPOTS:
        doc.add_heading(title, level=2)
        for text in paragraphs:
            doc.add_paragraph(text)

    doc.add_page_break()
    mark_new_page(doc.add_heading("三、经典游览线路", level=1))
    table = doc.add_table(rows=len(ROUTES), cols=3)
    table.style = "Table Grid"
    for row, cells in zip(table.rows, ROUTES):
        for cell, text in zip(row.cells, cells):
            cell.text = text

    doc.add_page_break()
    mark_new_page(doc.add_heading("四、实用信息", level=1))
    doc.add_heading("（一）门票与开放时间", level=2)
    for text in TICKETS:
        doc.add_paragraph(text, style="List Bullet")
    doc.add_heading("（二）交通", level=2)
    for text in TRAFFIC:
        doc.add_paragraph(text)

    doc.add_page_break()
    mark_new_page(doc.add_heading("（三）注意事项", level=2))
    for text in TIPS:
        doc.add_paragraph(text, style="List Number")
    # 这一行故意不套标题样式：加载器会把它当成正文，而不是 Title
    tip = doc.add_paragraph()
    tip.add_run("温馨提示：以上信息为示例内容，实际票价与开放时间请以景区官方发布为准。").bold = True

    path = os.path.join(DATA, "峨眉山讲解词.docx")
    try:
        doc.save(path)
    except PermissionError:
        raise SystemExit("保存失败：峨眉山讲解词.docx 正被别的程序占用，请先关掉 Word 里的这个文件再运行")
    return path


# ============================ PDF：car_info ============================
def page(title, body):
    return f"<h1>{title}</h1>{body}"


PDF_PAGES = [
    page(
        "领克汽车用户手册",
        "<p class='note'>说明：本文件是临时示例数据，车型和参数均为虚构。拿到老师的数据后，"
        "直接替换 data 文件夹里的同名文件即可。</p>"
        "<h2>目录</h2><ol>"
        "<li>车辆规格：车顶行李架、发动机参数、轮胎与胎压</li>"
        "<li>仪表与指示灯：仪表盘、常见指示灯</li>"
        "<li>保养信息：保修期限、保养周期</li>"
        "<li>多媒体与导航：蓝牙连接、导航设置</li>"
        "<li>应急处理：轮胎漏气、蓄电池亏电</li></ol>",
    ),
    page(
        "第一章 车辆规格",
        "<h2>1.1 车顶行李架</h2>"
        "<p><b>提示信息</b>车顶行李架的最大载荷为 75 公斤。装载行李时，应把较重的物品放在"
        "靠近车顶中央的位置，并让重量均匀分布在两侧横梁上。行李架上的物品必须用专用绑带牢固"
        "固定，行驶 50 公里后请停车检查一次。</p>"
        "<p><b>警告！</b>车顶装载物品后，车辆重心升高，转弯和刹车时的稳定性会下降。车顶载有"
        "行李时，最高车速不要超过每小时 120 公里，进入地下车库前请确认限高。</p>"
        "<p><b>说明！</b>建议使用原厂配件。使用非原厂行李架可能损坏车顶密封条，由此造成的"
        "损失不在质保范围内。</p>"
        "<h2>1.2 发动机参数</h2>"
        "<p>发动机类型：2.0T 涡轮增压。最大功率：254 马力。最大扭矩：350 牛·米。推荐使用"
        "95 号及以上无铅汽油。</p>"
        "<p><b>注意！</b>请勿使用含铅汽油或不符合标准的燃油添加剂，否则可能损坏三元催化器。</p>"
        "<h2>1.3 轮胎与胎压</h2>"
        "<p>标准胎压（冷车）：前轮 230 千帕，后轮 230 千帕。满载时后轮可以提高到 250 千帕。"
        "建议每月检查一次胎压，长途出行前务必检查。胎压过低会增加油耗并加剧轮胎磨损。</p>",
    ),
    page(
        "第二章 仪表与指示灯",
        "<h2>2.1 仪表盘</h2>"
        "<p>仪表盘分为转速表、车速表、油量表和水温表四个区域。中间的液晶屏可以切换显示"
        "续航里程、平均油耗和胎压信息，按方向盘右侧的菜单键即可切换。</p>"
        "<h2>2.2 常见指示灯</h2>"
        "<table><tr><th>指示灯</th><th>颜色</th><th>处理方法</th></tr>"
        "<tr><td>发动机故障灯</td><td>黄色</td><td>尽快到服务站检查</td></tr>"
        "<tr><td>机油压力灯</td><td>红色</td><td>立即停车熄火，联系救援</td></tr>"
        "<tr><td>胎压报警灯</td><td>黄色</td><td>停车检查轮胎气压</td></tr>"
        "<tr><td>蓄电池灯</td><td>红色</td><td>检查充电系统</td></tr></table>"
        "<h2>2.3 帮助信息</h2>"
        "<p><b>帮助信息</b>如果指示灯的含义不清楚，可以在中控屏的“车辆帮助”里查看图示说明，"
        "或者拨打客服电话 400-123-4567 咨询。</p>"
        "<p><b>图标和插图说明</b>本手册中的指示灯图标仅为示意，不同配置的车型图标样式可能"
        "略有差异，请以实车为准。</p>",
    ),
    page(
        "第三章 保养信息",
        "<h2>3.1 保修期限</h2>"
        "<p>整车质保：3 年或 10 万公里，以先到者为准。动力系统质保：5 年或 15 万公里。"
        "易损件（雨刮片、刹车片、灯泡等）不在质保范围内。</p>"
        "<h2>3.2 保养周期</h2>"
        "<p>首保：5000 公里或 6 个月，以先到者为准，免费更换机油和机油滤清器。</p>"
        "<p>常规保养：每 10000 公里或 12 个月进行一次，除更换机油机滤外，还要检查空气滤芯、"
        "空调滤芯、制动片和各类油液。</p>"
        "<table><tr><th>项目</th><th>更换周期</th></tr>"
        "<tr><td>机油、机油滤清器</td><td>每 10000 公里</td></tr>"
        "<tr><td>空气滤芯、空调滤芯</td><td>每 20000 公里</td></tr>"
        "<tr><td>火花塞</td><td>每 40000 公里</td></tr>"
        "<tr><td>变速箱油</td><td>每 60000 公里</td></tr></table>"
        "<p><b>提示信息</b>在灰尘较大的地区行驶，空气滤芯和空调滤芯的更换周期应缩短一半。</p>",
    ),
    page(
        "第四章 多媒体与导航",
        "<h2>4.1 蓝牙连接</h2>"
        "<p>打开手机蓝牙，在中控屏上进入“设置、连接、蓝牙”，点击“搜索新设备”，在手机上确认"
        "配对码一致后即可连接。首次连接成功后，下次上车会自动连接。</p>"
        "<h2>4.2 导航设置</h2>"
        "<p>在导航界面输入目的地后，可以选择“最快路线”“最短路线”或“避开高速”。导航播报音量"
        "可以在“设置、声音”里单独调整。地图数据每季度更新一次。</p>"
        "<p>更多使用技巧和地图更新，请访问 https://www.example.com/car/manual 查看视频教程。</p>"
        "<p>客服电话：400-123-4567。客服邮箱：support@example.com。</p>"
        "<h2>4.3 手机远程控制</h2>"
        "<p>在手机上安装官方应用并绑定车辆后，可以远程查看车辆位置、剩余油量，提前打开空调，"
        "以及远程锁车和解锁。</p>",
    ),
    page(
        "第五章 应急处理",
        "<h2>5.1 轮胎漏气</h2>"
        "<p><b>警告！</b>更换备胎前，必须把车停在平坦坚实的地面上，拉紧手刹，并在车后 150 米"
        "处放置三角警示牌。</p>"
        "<p>取出后备箱底板下的千斤顶和备胎，把千斤顶顶在车门下方的支撑点上，升起车身，"
        "按对角顺序拆下螺栓，换上备胎后同样按对角顺序拧紧。</p>"
        "<h2>5.2 蓄电池亏电</h2>"
        "<p>用搭电线连接救援车辆时，先接两车的正极，再把负极接到亏电车发动机舱的金属搭铁点上。"
        "启动救援车辆怠速运转几分钟后，再启动亏电车辆。</p>"
        "<h2>5.3 事故与救援</h2>"
        "<p><b>说明！</b>道路救援服务在质保期内免费提供，全天 24 小时可用。</p>"
        "<p class='end'>示例数据 v1.0</p>",
    ),
]

CSS = """
@page { size: A4; margin: 2.2cm; }
body { font-family: "Microsoft YaHei", "SimHei", sans-serif; font-size: 11pt; line-height: 1.8; }
h1 { font-size: 18pt; }
h2 { font-size: 13pt; margin-top: 14pt; }
p { margin: 6pt 0; text-align: justify; }
.note { color: #b00; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; }
th, td { border: 1px solid #999; padding: 4pt 8pt; text-align: left; }
.page { page-break-after: always; }
.page:last-child { page-break-after: auto; }
.end { color: #888; text-align: right; }
"""


def build_pdf():
    html = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
        "<title>car_info（示例数据）</title>"
        f"<style>{CSS}</style></head><body>"
        + "".join(f'<div class="page">{p}</div>' for p in PDF_PAGES)
        + "</body></html>"
    )
    html_path = os.path.join(tempfile.gettempdir(), "car_info_sample.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    pdf_path = os.path.join(DATA, "car_info.pdf")
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    profile = os.path.join(tempfile.gettempdir(), "edge_profile_for_sample_pdf")
    cmd = [
        EDGE, "--headless=new", "--disable-gpu", "--no-first-run",
        "--no-default-browser-check", f"--user-data-dir={profile}",
        "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}",
        "file:///" + html_path.replace("\\", "/"),
    ]
    subprocess.run(cmd, capture_output=True, timeout=120)
    # 等 Edge 把文件写完
    last = -1
    for _ in range(30):
        size = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else -1
        if size > 0 and size == last:
            break
        last = size
        time.sleep(1)
    os.remove(html_path)
    return pdf_path


if __name__ == "__main__":
    word_path = build_word()
    print("已生成：", word_path)
    pdf_path = build_pdf()
    if os.path.exists(pdf_path):
        print("已生成：", pdf_path)
    else:
        print("PDF 生成失败：没有找到输出文件，请确认电脑上装有 Edge 浏览器")
