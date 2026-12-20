from __future__ import annotations

import html
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / "artifacts" / "presentations" / "legacy-proactive-tree" / "ppt-proactive"
SVG_DIR = ROOT / "authoring-svg-flat"
NOTES_DIR = ROOT / "notes"

NAVY = "#042F68"
GOLD = "#987B3C"
INK = "#263747"
MUTED = "#5F6F7E"
PALE = "#F1F4F8"
LIGHT_BLUE = "#EAF0F7"
WHITE = "#FFFFFF"


def esc(value: str) -> str:
    return html.escape(value, quote=False)


def text(x: float, y: float, value: str | list[str], *, size: int = 22,
         fill: str = INK, weight: str = "normal", anchor: str = "start",
         line: float = 1.42, family: str | None = None) -> str:
    lines = [value] if isinstance(value, str) else value
    family_attr = f' font-family="{family}"' if family else ""
    spans = []
    for i, item in enumerate(lines):
        dy = "0" if i == 0 else f"{size * line:.1f}"
        spans.append(f'<tspan x="{x}" dy="{dy}">{esc(item)}</tspan>')
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" xml:space="preserve" '
            f'font-size="{size}" fill="{fill}" font-weight="{weight}"{family_attr}>'
            + "".join(spans) + "</text>")


def group(group_id: str, bounds: tuple[int, int, int, int], body: str) -> str:
    x, y, w, h = bounds
    return f'<g id="{group_id}" data-pptx-bounds="{x} {y} {w} {h}">{body}</g>'


def box(x: int, y: int, w: int, h: int, *, fill: str = WHITE,
        stroke: str = NAVY, dash: bool = False, radius: int = 12,
        shadow: bool = False, width: float = 1.5) -> str:
    dash_attr = ' stroke-dasharray="7 6"' if dash else ""
    shadow_attr = ' filter="url(#shadow)"' if shadow else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dash_attr}{shadow_attr}/>' )


def status_badge(x: int, y: int, label: str, kind: str) -> str:
    if kind == "implemented":
        return box(x, y, 92, 30, fill=NAVY, stroke=NAVY, radius=15) + text(x + 46, y + 21, label, size=15, fill=WHITE, weight="bold", anchor="middle")
    if kind == "prototype":
        return box(x, y, 92, 30, fill=WHITE, stroke=GOLD, radius=15, width=2) + text(x + 46, y + 21, label, size=15, fill=GOLD, weight="bold", anchor="middle")
    return box(x, y, 92, 30, fill=WHITE, stroke=MUTED, dash=True, radius=15) + text(x + 46, y + 21, label, size=15, fill=MUTED, weight="bold", anchor="middle")


def arrow(x: int, y: int, *, color: str = NAVY, size: int = 28) -> str:
    return text(x, y, "→", size=size, fill=color, weight="bold", anchor="middle", family="Arial")


def header(section: str, title_value: str, *, width: int = 900) -> str:
    body = (f'<rect x="48" y="28" width="190" height="64" fill="{NAVY}"/>'
            + text(143, 69, section, size=24, fill=WHITE, weight="bold", anchor="middle", family="Arial")
            + text(262, 71, title_value, size=36, fill=NAVY, weight="bold"))
    return group("header", (48, 28, width, 64), body)


def logo() -> str:
    return '<image id="logo" data-pptx-role="logo" href="../images/image1.png" x="1048.5" y="-38.89" width="240.1" height="160.07" preserveAspectRatio="none"/>'


def footer(page: int, sources: list[str] | None = None) -> str:
    source_lines = sources or []
    body = []
    if source_lines:
        if len(source_lines) == 1:
            body.append(text(24, 700, source_lines[0], size=14, fill=NAVY))
        else:
            body.append(text(24, 682, source_lines[0], size=14, fill=NAVY))
            body.append(text(24, 702, source_lines[1], size=14, fill=NAVY))
    body.append(text(1233, 700, f"{page:02d} / 23", size=16, fill=NAVY, anchor="end", family="Arial"))
    return group("footer", (23, 662, 1210, 47), "".join(body))


def takeaway(value: str) -> str:
    return group("takeaway", (80, 602, 1120, 50), text(640, 634, value, size=27, fill=NAVY, weight="bold", anchor="middle"))


def svg(body: str) -> str:
    return ("<svg xmlns=\"http://www.w3.org/2000/svg\" version=\"1.1\" width=\"1280\" height=\"720\" "
            "viewBox=\"0 0 1280 720\" font-family=\"Arial, 'Microsoft YaHei', sans-serif\" "
            "data-pptx-page-role=\"content\">"
            "<defs><filter id=\"shadow\" x=\"-25%\" y=\"-25%\" width=\"150%\" height=\"150%\">"
            "<feDropShadow dx=\"1\" dy=\"4\" stdDeviation=\"5\" flood-color=\"#042F68\" flood-opacity=\"0.12\"/>"
            "</filter></defs>"
            f'<rect id="background" data-pptx-role="background" x="0" y="0" width="1280" height="720" fill="{WHITE}"/>'
            + body + "</svg>\n")


def slide1() -> str:
    title_body = text(48, 82, "IdeaAgent", size=50, fill=NAVY, weight="bold", family="Arial") + text(48, 139, "在合适时机补全科研讨论中的关键前提", size=34, fill=NAVY, weight="bold")
    question_body = box(48, 182, 1184, 108, fill=WHITE, stroke=WHITE, shadow=True) + text(72, 220, "核心研究问题", size=25, fill=NAVY, weight="bold") + text(72, 260, "如何在较低打扰下获得关键用户输入，帮助推进会后调研？", size=25, fill=INK)
    labels = ["会议记录", "问题规划", "选择交互时机", "用户回答", "调研与简报"]
    kinds = ["implemented", "implemented", "prototype", "implemented", "implemented"]
    blocks = []
    x0, y0, w, h, gap = 48, 350, 210, 102, 34
    for i, (label, kind) in enumerate(zip(labels, kinds)):
        x = x0 + i * (w + gap)
        stroke = NAVY if kind == "implemented" else GOLD
        blocks.append(box(x, y0, w, h, fill=WHITE, stroke=stroke, dash=(kind != "implemented"), shadow=(kind == "implemented")))
        blocks.append(status_badge(x + 59, y0 + 14, "已实现" if kind == "implemented" else "IMU 原型", kind))
        blocks.append(text(x + w/2, y0 + 75, label, size=23, fill=NAVY, weight="bold", anchor="middle"))
        if i < 4:
            blocks.append(arrow(x + w + gap/2, y0 + 62))
    plan_body = box(422, 486, 436, 62, fill=WHITE, stroke=MUTED, dash=True) + status_badge(438, 502, "计划", "planned") + text(546, 525, "音频辅助判断持续讲话等线索", size=20, fill=MUTED)
    return svg(logo() + group("cover-title", (48, 38, 900, 130), title_body) + group("research-question", (48, 182, 1184, 108), question_body) + group("main-flow", (48, 350, 1184, 102), "".join(blocks)) + group("audio-plan", (422, 486, 436, 62), plan_body) + takeaway("IdeaAgent 将科研问题规划、主动询问与会后调研连接起来。") + footer(1))


def slide2() -> str:
    scenario = box(48, 130, 1184, 74, fill=LIGHT_BLUE, stroke=LIGHT_BLUE) + text(640, 177, "例：会议讨论“使用公开数据做活动识别”", size=29, fill=NAVY, weight="bold", anchor="middle")
    left = box(48, 236, 360, 245, fill=WHITE, stroke=NAVY, shadow=True) + text(72, 276, "可检索的问题", size=27, fill=NAVY, weight="bold") + text(72, 323, ["数据集有什么标签？", "查论文、数据卡与公开说明"], size=22, fill=INK) + status_badge(72, 407, "公开证据", "implemented")
    middle = box(460, 236, 360, 245, fill=WHITE, stroke=GOLD, shadow=True) + text(484, 276, "需要研究者确认", size=27, fill=NAVY, weight="bold") + text(484, 323, ["任务必须定位动作边界吗？", "答案改变数据与评价选择"], size=22, fill=INK) + status_badge(484, 407, "用户输入", "prototype")
    right = box(872, 236, 360, 245, fill=WHITE, stroke=MUTED, dash=True) + text(896, 276, "交互时机", size=27, fill=NAVY, weight="bold") + text(896, 323, ["用户此刻未必方便回答", "立即询问和持续等待都有成本"], size=22, fill=INK) + status_badge(896, 407, "待验证", "planned")
    decision = box(238, 515, 804, 56, fill=PALE, stroke=PALE) + text(640, 550, "研究者答复决定：边界定位任务  或  片段活动分类", size=23, fill=NAVY, weight="bold", anchor="middle")
    return svg(logo() + header("Problem", "会后调研需要公开证据与研究者输入") + group("scenario", (48, 130, 1184, 74), scenario) + group("public-evidence", (48, 236, 360, 245), left) + group("researcher-input", (460, 236, 360, 245), middle) + group("timing-cost", (872, 236, 360, 245), right) + group("downstream-decision", (238, 515, 804, 56), decision) + takeaway("部分调研需要先确认研究者的要求，而获得答案需要合适的交互时机。") + footer(2, ["Vanukuru et al. (2025), Temporal Work"]))


def research_card(x: int, y: int, title_value: str, interaction: str, output: str, boundary: str) -> str:
    return box(x, y, 368, 184, fill=WHITE, stroke=NAVY, dash=True) + text(x + 20, y + 34, title_value, size=23, fill=NAVY, weight="bold", family="Arial") + text(x + 20, y + 68, interaction, size=19, fill=INK) + text(x + 20, y + 100, output, size=19, fill=INK) + text(x + 20, y + 148, boundary, size=18, fill=GOLD, weight="bold")


def slide3() -> str:
    cards = [(48, 132, "InsightToast [1]", "输入：会议对话", "交互/输出：主动检索并推送证据", "边界：侧重提供信息"), (456, 132, "Are We On Track? [3]", "输入：会议目标与回放", "交互/输出：主动反思提问", "边界：可能打断讨论"), (864, 132, "CoLabScience [2]", "输入：科研会议对话", "交互/输出：主动介入并建议", "边界：主要使用模拟对话"), (48, 336, "Omakase [4]", "输入：项目文档与阶段", "交互/输出：排序问题，用户可调整", "边界：问题交给深度检索"), (456, 336, "Scideator [5]", "输入：目的、机制与评价要素", "交互/输出：重组构思并查新颖性", "边界：用户主动操控"), (864, 336, "Temporal Work [6]", "输入：跨会议材料", "交互/输出：回顾、交接与浏览", "边界：效果评价仍待深化")]
    bodies = [group(f"study-{i+1}", (x, y, 368, 184), research_card(x, y, *vals)) for i, (x, y, *vals) in enumerate(cards)]
    return svg(logo() + header("SOTA / Limit", "会议与科研助手已经做到什么") + "".join(bodies) + takeaway("现有系统已能主动提供信息和科研建议，本项目进一步关注获取用户输入的时机与用途。") + footer(3, ["[1] Abolnejadian & Brehmer (2026) · [2] Wu et al. (2026) · [3] Chen et al. (2025)", "[4] Siangliulue et al. (2026) · [5] Radensky et al. (2026) · [6] Vanukuru et al. (2025)"]))


def list_entry(x: int, y: int, title_value: str, lines: list[str], *, tag: str | None = None) -> str:
    body = text(x, y, title_value, size=23, fill=NAVY, weight="bold", family="Arial") + text(x, y + 34, lines, size=19, fill=INK, line=1.35)
    if tag:
        body += text(x, y + 91, tag, size=16, fill=GOLD, weight="bold")
    return body


def slide4() -> str:
    left = box(48, 136, 568, 438, fill=WHITE, stroke=NAVY, dash=True) + text(72, 176, "澄清策略：问什么", size=27, fill=NAVY, weight="bold") + list_entry(72, 228, "CLAM [7]", ["只在模型不确定时询问", "降低不必要的用户负担"]) + list_entry(72, 342, "Active Task Disambiguation [8]", ["比较候选答案可能带来的变化", "选择预期信息增益较高的问题"]) + list_entry(72, 470, "SAGE-Agent [9]", ["同时考虑信息价值与询问成本", "决定询问或继续执行工具"])
    right = box(664, 136, 568, 438, fill=WHITE, stroke=NAVY, dash=True) + text(688, 176, "可穿戴交互：从哪里问", size=27, fill=NAVY, weight="bold") + list_entry(688, 228, "Memoro [10]", ["Queryless 模式仍需按键触发", "戒指是移动场景入口设计"], tag="研究原型") + list_entry(688, 342, "Quiet Scribe [11]", ["Apple Watch 录音", "身份不确定时在终端确认"], tag="官网功能描述") + list_entry(688, 470, "Halliday [12]", ["眼镜端确认会议决策和未决项", "支持后续检索入口"], tag="官网功能描述")
    return svg(logo() + header("SOTA / Limit", "澄清策略与可穿戴交互已有基础") + group("clarification-column", (48, 136, 568, 438), left) + group("wearable-column", (664, 136, 568, 438), right) + takeaway("澄清方法与可穿戴入口已有先例，具体询问时机仍需结合情境设计。") + footer(4, ["[7] Kuhn et al. (2023) · [8] Kobalczyk et al. (2025) · [9] Suri et al. (2026)", "[10] Zulfikar et al. (2024) · [11] Quiet Scribe (2026) · [12] Halliday (2026)"]))


def slide5() -> str:
    row_y = [184, 260, 336, 412]
    names = ["持续音视频：EgoVoice", "声音与情境：Mishra 等", "多模态数据：INPROSH", "活动断点：Obuchi 等"]
    evidence = ["视频与音频判断沉默或指导", "活动、交谈、声音、位置和时间", "家庭情境与可打扰标签", "步行转静止等转换时刻"]
    choice = [["情境丰富", "首版不采用持续视频"], ["借鉴谈话与环境线索", "回复标签不等于短交互意愿"], ["参考标签与模态", "移动科研场景需再验证"], ["规则明确", "用活动识别建立候选窗口"]]
    table = box(48, 132, 1184, 360, fill=WHITE, stroke=NAVY) + f'<rect x="48" y="132" width="1184" height="52" fill="{NAVY}"/>' + text(72, 166, "路线与研究", size=21, fill=WHITE, weight="bold") + text(382, 166, "能提供的依据", size=21, fill=WHITE, weight="bold") + text(770, 166, "本项目中的取舍", size=21, fill=WHITE, weight="bold") + '<line x1="350" y1="132" x2="350" y2="492" stroke="#D7DEE6"/><line x1="738" y1="132" x2="738" y2="492" stroke="#D7DEE6"/>'
    for i, y in enumerate(row_y):
        if i:
            table += f'<line x1="48" y1="{y}" x2="1232" y2="{y}" stroke="#D7DEE6"/>'
        table += text(72, y + 34, names[i], size=19, fill=NAVY, weight="bold") + text(374, y + 34, evidence[i], size=18, fill=INK) + text(762, y + 25, choice[i], size=18, fill=INK, line=1.35)
    extra = box(48, 512, 1184, 66, fill=PALE, stroke=PALE) + text(72, 538, "补充启示", size=20, fill=NAVY, weight="bold") + text(205, 538, "ProAgent：低成本传感器常开，高成本感知按需启动", size=18, fill=INK) + text(205, 564, "ProMemAssist：干预收益应扣除替换与干扰成本", size=18, fill=INK)
    return svg(logo() + header("SOTA / Limit", "主动交互时机的感知路线与取舍") + group("timing-comparison", (48, 132, 1184, 360), table) + group("additional-insights", (48, 512, 1184, 66), extra) + takeaway("本项目选择“IMU 活动断点＋音频线索”的轻量方案，并进一步验证用户是否愿意回答。") + footer(5, ["[13] Kim et al. (2026) · [14] Mishra et al. (2017) · [15] Bang et al. (2026) · [16] Obuchi et al. (2016)", "[17] Yang et al. (2025), ProAgent · [18] Pu et al. (2025), ProMemAssist"]))


def slide6() -> str:
    steps = [(48, "存在待答问题", "implemented", "已实现"), (328, "步行转静止", "prototype", "IMU 原型"), (608, "音频辅助判断", "planned", "计划"), (888, "询问“现在方便吗？”", "prototype", "已有入口")]
    bodies = []
    for i, (x, label, kind, badge) in enumerate(steps):
        stroke = NAVY if kind == "implemented" else GOLD if kind == "prototype" else MUTED
        bodies.extend([box(x, 168, 240, 112, fill=WHITE, stroke=stroke, dash=(kind == "planned"), shadow=(kind != "planned")), status_badge(x + 74, 184, badge, kind), text(x + 120, 253, label, size=22, fill=NAVY, weight="bold", anchor="middle")])
        if i < 3:
            bodies.append(arrow(x + 260, 232))
    invite = box(378, 332, 524, 68, fill=LIGHT_BLUE, stroke=NAVY) + text(640, 375, "用户确认是否开始简短交互", size=25, fill=NAVY, weight="bold", anchor="middle")
    now = box(178, 456, 360, 94, fill=WHITE, stroke=NAVY, shadow=True) + text(358, 493, "现在方便", size=25, fill=NAVY, weight="bold", anchor="middle") + text(358, 527, "打开问题，保存答复并续跑", size=19, fill=INK, anchor="middle")
    later = box(742, 456, 360, 94, fill=WHITE, stroke=GOLD, dash=True) + text(922, 493, "稍后", size=25, fill=GOLD, weight="bold", anchor="middle") + text(922, 527, "保留问题，等待下次查看", size=19, fill=INK, anchor="middle")
    branches = '<line x1="640" y1="400" x2="640" y2="430" stroke="#042F68" stroke-width="2"/><line x1="358" y1="430" x2="922" y2="430" stroke="#042F68" stroke-width="2"/><line x1="358" y1="430" x2="358" y2="456" stroke="#042F68" stroke-width="2"/><line x1="922" y1="430" x2="922" y2="456" stroke="#042F68" stroke-width="2"/>'
    return svg(logo() + header("Opportunity", "在候选空闲窗口邀请用户补充关键前提") + group("candidate-window-flow", (48, 168, 1080, 112), "".join(bodies)) + group("user-confirmation", (178, 332, 924, 218), branches + invite + now + later) + takeaway("活动与音频提供候选窗口，用户确认决定是否开始交互。") + footer(6, ["Obuchi et al. (2016) · Mishra et al. (2017) · Yang et al. (2025), ProAgent"]))


def slide7() -> str:
    rows = [("情境信息与感知成本", ["采用 IMU 活动断点；音频辅助属于计划", "首版不依赖持续视频理解"], "IMU 原型 / 音频计划"), ("及时询问与误打扰", ["感知结果只生成候选窗口；加入“现在方便／稍后”", "提醒间隔控制待加入"], "入口已实现 / 间隔计划"), ("等待答案与调研推进", ["先等待；同一问题三次未答后采用显式默认假设", "每场最多登记 5 个问题"], "当前实现")]
    body = box(48, 138, 1184, 384, fill=WHITE, stroke=NAVY) + f'<rect x="48" y="138" width="1184" height="52" fill="{NAVY}"/>' + text(72, 172, "设计难点", size=21, fill=WHITE, weight="bold") + text(360, 172, "本项目的处理", size=21, fill=WHITE, weight="bold") + text(1035, 172, "状态", size=21, fill=WHITE, weight="bold") + '<line x1="330" y1="138" x2="330" y2="522" stroke="#D7DEE6"/><line x1="990" y1="138" x2="990" y2="522" stroke="#D7DEE6"/>'
    for i, (challenge, treatment, state) in enumerate(rows):
        y = 190 + i * 110
        if i:
            body += f'<line x1="48" y1="{y}" x2="1232" y2="{y}" stroke="#D7DEE6"/>'
        body += text(72, y + 45, challenge, size=22, fill=NAVY, weight="bold") + text(354, y + 33, treatment, size=19, fill=INK, line=1.35) + text(1014, y + 45, state, size=17, fill=GOLD if "计划" in state or "原型" in state else NAVY, weight="bold")
    metrics = box(104, 548, 1072, 42, fill=PALE, stroke=PALE) + text(640, 576, "评价：接受率、误打扰、澄清完成率、等待时间", size=21, fill=NAVY, weight="bold", anchor="middle")
    return svg(logo() + header("Challenge", "主动交互的三项设计权衡") + group("tradeoff-table", (48, 138, 1184, 384), body) + group("evaluation-metrics", (104, 548, 1072, 42), metrics) + takeaway("主动时机需要同时权衡感知成本、用户意愿和调研等待。") + footer(7, ["Obuchi et al. (2016) · Mishra et al. (2017) · src/ideaagent/app.py / src/ideaagent/meetings/organizer.py"]))


def slide8() -> str:
    source = box(48, 142, 300, 132, fill=WHITE, stroke=NAVY, shadow=True) + status_badge(68, 158, "已实现", "implemented") + text(68, 213, "规划答案来源", size=25, fill=NAVY, weight="bold") + text(68, 250, "user / web / academic", size=21, fill=INK, family="Arial")
    userq = box(398, 142, 300, 132, fill=WHITE, stroke=GOLD, shadow=True) + status_badge(418, 158, "已实现", "implemented") + text(418, 213, "处理 user 任务", size=25, fill=NAVY, weight="bold") + text(418, 250, "进入待答队列", size=21, fill=INK)
    timing = box(748, 142, 484, 132, fill=WHITE, stroke=GOLD, dash=True) + status_badge(768, 158, "IMU 原型", "prototype") + status_badge(872, 158, "音频计划", "planned") + text(768, 213, "选择邀请时机", size=25, fill=NAVY, weight="bold") + text(768, 250, "活动断点＋音频线索＋用户确认", size=21, fill=INK)
    answer = box(48, 330, 360, 138, fill=WHITE, stroke=NAVY, shadow=True) + status_badge(68, 346, "已实现", "implemented") + text(68, 400, "保存原始答复", size=25, fill=NAVY, weight="bold") + text(68, 438, "重新规划任务、查询与依赖", size=20, fill=INK)
    default = box(460, 330, 360, 138, fill=WHITE, stroke=GOLD, dash=True) + status_badge(480, 346, "当前规则", "prototype") + text(480, 400, "三次未答", size=25, fill=NAVY, weight="bold") + text(480, 438, "记录默认假设后继续规划", size=20, fill=INK)
    research = box(872, 330, 360, 138, fill=WHITE, stroke=NAVY, shadow=True) + status_badge(892, 346, "已实现", "implemented") + text(892, 400, "检索与综合", size=25, fill=NAVY, weight="bold") + text(892, 434, ["DeepSeek：当前公开信息", "ScholarQA：计划接入学术调研"], size=18, fill=INK, line=1.35)
    boundary = box(148, 510, 984, 60, fill=PALE, stroke=PALE) + text(640, 536, "工程边界", size=19, fill=NAVY, weight="bold", anchor="middle") + text(640, 562, "腕上入口与音频辅助仍需接入和真机验收", size=19, fill=INK, anchor="middle")
    return svg(logo() + header("系统方案", "答案来源、主动时机与调研续跑") + group("source-planning", (48, 142, 1184, 132), source + userq + timing + arrow(373, 218) + arrow(723, 218)) + group("answer-and-research", (48, 330, 1184, 138), answer + default + research + arrow(434, 410) + arrow(846, 410)) + group("implementation-boundary", (148, 510, 984, 60), boundary) + takeaway("完整设计连接“问谁、何时问、得到答案后如何继续调研”。") + footer(8, ["src/ideaagent/app.py · src/ideaagent/meetings/organizer.py · src/ideaagent/interaction/har_runtime.py · mobile/android"]))


SLIDES = {"slide_01.svg": slide1(), "slide_02.svg": slide2(), "slide_03.svg": slide3(), "slide_04.svg": slide4(), "slide_05_timing.svg": slide5(), "slide_05.svg": slide6(), "slide_06.svg": slide7(), "slide_08_system.svg": slide8()}


NOTES = {
    "slide_01.md": """【讲稿】\nIdeaAgent 关注一个具体问题：科研讨论结束后，系统如何在较低打扰下获得会改变调研方向的用户输入。当前原型已经连接会议记录、整场规划、用户澄清、外部检索和带出处简报；手机 IMU 已有活动断点原型，音频辅助择时仍在计划中。\n\n【提示｜仅供提示，不朗读】\n已接通流程使用实线和“已实现”标签。IMU 标为原型，音频辅助标为计划。所有后续数值保留各自的样本和实验条件。""",
    "slide_02.md": """【讲稿】\n这一页用活动识别贯穿后续论证。数据集包含哪些标签，可以通过论文和数据卡检索；我们的任务是否必须定位动作边界，需要研究者确认。这个回答会改变数据集筛选和评价方法，但研究者此刻未必方便开始交互，因此系统还要处理提问时机和等待成本。\n\n【提示｜仅供提示，不朗读】\n这里展示缺少哪项输入以及它影响的决定，不声称 LLM 无法归纳科研讨论。IdeaAgent 的场景是保护并推进讨论中产生的灵感，通过初步调研帮助用户判断背景、可行性与相近工作。""",
    "slide_03.md": """【讲稿】\n六项工作覆盖三种不同交互形式：系统主动提供信息，用户主动操控科研工具，以及系统主动介入或提问。InsightToast 主动检索会议中的信息需求；Are We On Track 主动发起目标反思；CoLabScience 研究科研对话中的介入时机。Omakase 已能从项目文档推断阶段、生成和排序问题，并允许用户调整方向。Scideator 通过科研要素交互生成构思，Temporal Work 支持跨会议延续。\n\n【提示｜仅供提示，不朗读】\nOmakase 的项目阶段感知、问题排序和用户控制均属于已有能力。CoLabScience 主要使用模拟科研对话。页面只保留能力和评价边界，具体方法在讲稿展开。\n\n文献链接：\n[1] https://arxiv.org/html/2608.31115v1\n[2] https://arxiv.org/html/2604.15588v1\n[3] https://seanrintel.com/publications/are-we-on-track-ai-assisted-active-and-passive-goal-reflection-during-meetings.html\n[4] https://arxiv.org/html/2604.08898v1\n[5] https://arxiv.org/html/2409.14634v4\n[6] https://www.microsoft.com/en-us/research/publication/designing-interfaces-that-support-temporal-work-across-meetings-with-generative-ai/""",
    "slide_04.md": """【讲稿】\n澄清研究回答“问什么”。CLAM 只在模型不确定时询问；Active Task Disambiguation 比较候选答案会怎样改变解空间；SAGE-Agent 同时权衡信息价值和询问成本。可穿戴研究和产品回答“从哪里问”。Memoro 的 Queryless 模式仍需要用户按键触发；Quiet Scribe 通过 Apple Watch 录音，并在身份不确定时请求确认；Halliday 的官网描述了眼镜端会议决策确认、未决项和检索入口。\n\n【提示｜仅供提示，不朗读】\n区分学术实验、研究原型和官网功能描述。Memoro 不写成已验收的自主戒指提问。Quiet Scribe 与 Halliday 的功能描述不作为独立科研效果证据。\n\n文献链接：\n[7] https://arxiv.org/html/2212.07769v2\n[8] https://arxiv.org/html/2502.04485v1\n[9] https://arxiv.org/html/2511.08798v2\n[10] https://arxiv.org/html/2403.02135v1\n[11] https://quietscribe.app/en/\n[12] https://www.hallidayglobal.com/flow""",
    "slide_05_timing.md": """【讲稿】\n这一页比较主动交互时机的感知路线。EgoVoice 使用持续第一人称视频和音频，能联合判断保持沉默或提供指导，但需要持续处理和模型训练。Mishra 等结合活动、声音、交谈、位置和时间预测 EMA 是否会被回答；这个标签不能直接等同于用户愿意开始一次简短交互。INPROSH 提供家庭智能音箱的多模态情境和可打扰标签。Obuchi 等研究活动转换时刻，为步行转静止的候选窗口提供了可复用规则。\n\nProAgent 的启示是让低成本传感器常开，再按需启动高成本感知；ProMemAssist 则把替换和干扰成本纳入干预时机。首版采用 IMU 活动断点，并计划加入音频线索，仍需直接验证用户是否愿意回答。\n\n【提示｜仅供提示，不朗读】\nObuchi 等的最佳情况改善数值只对应特定实验条件，不写成 IdeaAgent 收益。Excel 中其余主动可穿戴工作保留为资料来源，不在页面继续扩展。\n\n文献链接：\n[13] https://arxiv.org/html/2610.12248v1\n[14] https://doi.org/10.1145/3123024.3124571\n[15] https://www.nature.com/articles/s41597-026-07618-0\n[16] https://keio.elsevierpure.com/en/publications/investigating-interruptibility-at-activity-breakpoints-using-smar/\n[17] https://arxiv.org/abs/2512.06721\n[18] ProMemAssist, UIST 2025""",
    "slide_05.md": """【讲稿】\n系统只有在存在待答问题时才开始寻找候选窗口。当前 IMU 原型用步行转静止建立候选时机；计划中的音频模块检查持续讲话等线索，帮助暂缓邀请。系统再问“现在方便吗？”，由用户决定是否进入问题。选择稍后时保留问题，用户方便时可以重新打开应用查看。\n\n【提示｜仅供提示，不朗读】\n静止和安静只提供候选依据。当前手机入口已经显示“现在方便／稍后”，音频模块尚未接入。提醒间隔控制仍属于计划。""",
    "slide_06.md": """【讲稿】\n三个权衡对应三组评价。第一，低成本 IMU 能减少持续视频处理，但音频会增加感知和隐私成本。第二，候选窗口可能仍会误打扰，因此系统保留“现在方便／稍后”确认。第三，系统先等待用户回答；按当前实现，同一问题三次未答后采用显式默认假设继续，每场最多登记五个不同问题。\n\n【提示｜仅供提示，不朗读】\n时机效果需要看接受率、误打扰、澄清完成率和等待时间。活动识别准确率只说明感知模型表现，不能单独证明询问时机有效。""",
    "slide_08_system.md": """【讲稿】\n完整流程先规划答案来源。web 和 academic 任务进入检索路径，user 任务进入待答队列。IMU 原型和计划中的音频模块选择邀请时机，用户确认后保存原始答复并整体重规划。按当前规则，三次未答的问题会记录显式默认假设后继续。DeepSeek 当前负责公开信息查询，ScholarQA 仍是计划中的学术深度调研接入。\n\n【提示｜仅供提示，不朗读】\n已实现流程、IMU 原型和计划模块均有文字标签。腕上入口、音频辅助和 ScholarQA 尚未完成接入与真机验收。""",
}


def write_revision() -> None:
    for name, content in SLIDES.items():
        (SVG_DIR / name).write_text(content, encoding="utf-8")
    for name, content in NOTES.items():
        (NOTES_DIR / name).write_text(content.strip() + "\n", encoding="utf-8")
    for source_slide in range(7, 22):
        output_page = source_slide + 2
        path = SVG_DIR / f"slide_{source_slide:02d}.svg"
        content = path.read_text(encoding="utf-8")
        content, count = re.subn(r"\d{2} / (?:21|23)", f"{output_page:02d} / 23", content)
        if count != 1:
            raise RuntimeError(f"Expected one page number in {path.name}, found {count}")
        path.write_text(content, encoding="utf-8")
    pages = [{"source_slide": 1}, {"source_slide": 2}, {"source_slide": 3}, {"source_slide": 4}, {"source_slide": 3, "svg": "slide_05_timing.svg"}, {"source_slide": 5}, {"source_slide": 6}, {"source_slide": 7, "svg": "slide_08_system.svg"}, {"source_slide": 7}, {"source_slide": 8}]
    pages.extend({"source_slide": i} for i in range(9, 22))
    (ROOT / "page_plan.json").write_text(json.dumps({"schema": "ppt-master.roundtrip-page-plan.v1", "pages": pages}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_revision()
