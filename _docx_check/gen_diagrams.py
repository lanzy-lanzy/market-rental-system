# -*- coding: utf-8 -*-
"""
High-quality, formally-designed UML diagram generator for the
Web-Based Public Market Rental and Collection Management System.

Renders portrait, full-page diagrams (6.0 x 8.5 in) that fill the usable
page area of the research document (Letter, 6.0 x 9.0 usable).

All class attributes are taken STRICTLY from core/models.py.
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Ellipse, FancyArrowPatch, Rectangle

SERIF = 'DejaVu Serif'
DPI = 300
W, H = 60.0, 85.0            # data units; 1 unit = 0.1 inch at figsize 6x8.5
FIGW, FIGH = 6.0, 8.5

# Pure black-and-white / grayscale palette (no color).
INK = '#000000'        # primary black
ACCENT = '#000000'     # formerly blue; now solid black
LIGHT = '#efefef'      # light gray fill (decision diamonds)
LIGHT2 = '#e2e2e2'     # light gray fill
GRAY = '#333333'       # body text
MIDGRAY = '#555555'    # stereotypes
BORDER = '#999999'     # subtle borders
PANEL = '#f4f4f4'      # system boundary panel
WHITE = '#ffffff'


def new_canvas():
    fig = plt.figure(figsize=(FIGW, FIGH), dpi=DPI)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)        # y increases downward
    ax.set_aspect('equal')
    ax.axis('off')
    return fig, ax


# ---- Flowchart primitives (Activity Diagram) ----
def terminator(ax, cx, cy, w, h, text, fill=INK, color=WHITE, fs=10.5):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                 boxstyle="round,pad=0,rounding_size=%.2f" % (h / 2),
                 linewidth=1.6, edgecolor=INK, facecolor=fill))
    ax.text(cx, cy, text, ha='center', va='center', fontsize=fs,
            fontweight='bold', family=SERIF, color=color)


def process(ax, cx, cy, w, h, head, body=None, fs=8.0, hfs=9.6):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                 boxstyle="round,pad=0,rounding_size=0.6",
                 linewidth=1.5, edgecolor=INK, facecolor=WHITE))
    if body:
        ax.text(cx, cy - h / 2 + 2.6, head, ha='center', va='center',
                fontsize=hfs, fontweight='bold', family=SERIF, color=INK)
        ax.text(cx, cy + 1.5, body, ha='center', va='center',
                fontsize=fs, family=SERIF, color=GRAY)
    else:
        ax.text(cx, cy, head, ha='center', va='center',
                fontsize=hfs, fontweight='bold', family=SERIF, color=INK)


def decision(ax, cx, cy, w, h, text, fs=8.8):
    pts = [(cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2), (cx - w / 2, cy)]
    ax.add_patch(Polygon(pts, closed=True, linewidth=1.5,
                 edgecolor=INK, facecolor=LIGHT))
    ax.text(cx, cy, text, ha='center', va='center', fontsize=fs,
            fontweight='bold', family=SERIF, color=INK)


def arrow(ax, x1, y1, x2, y2, label=None, lx=None, ly=None, fs=8.2):
    a = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle='-|>',
                        mutation_scale=14, linewidth=1.5, color=INK,
                        shrinkA=0, shrinkB=0)
    ax.add_patch(a)
    if label:
        ax.text(lx if lx is not None else (x1 + x2) / 2,
                ly if ly is not None else (y1 + y2) / 2,
                label, ha='center', va='center', fontsize=fs,
                family=SERIF, color=INK,
                bbox=dict(boxstyle='round,pad=0.12', fc=WHITE, ec='none'))


def polyline_arrow(ax, points, label=None, lx=None, ly=None, fs=8.2):
    for i in range(len(points) - 2):
        ax.plot([points[i][0], points[i + 1][0]],
                [points[i][1], points[i + 1][1]], color=INK, lw=1.5,
                solid_capstyle='round')
    arrow(ax, points[-2][0], points[-2][1], points[-1][0], points[-1][1])
    if label:
        ax.text(lx, ly, label, ha='center', va='center', fontsize=fs,
                family=SERIF, color=INK,
                bbox=dict(boxstyle='round,pad=0.12', fc=WHITE, ec='none'))


# ===========================================================================
# FIGURE 3.3 - ACTIVITY DIAGRAM (Flowchart)
# ===========================================================================
def build_activity(out):
    fig, ax = new_canvas()

    cx = 22
    bw = 40
    pen_cx = 47      # penalty branch sits to the right, within margins

    # Vertical spine (y increases downward); spread across the full page.
    terminator(ax, cx, 6.0, 18, 4.6, "START")
    arrow(ax, cx, 8.3, cx, 11.6)

    process(ax, cx, 17.4, bw, 8.2, "1. User Login & Role Authentication",
            "Administrator, Market Collector, or Tenant signs in via RBAC")
    arrow(ax, cx, 21.5, cx, 24.8)

    process(ax, cx, 30.6, bw, 8.2, "2. Search & Select Tenant Account",
            "Query by Tenant Name, Stall Number, or Contract Reference")
    arrow(ax, cx, 34.7, cx, 38.0)

    process(ax, cx, 43.8, bw, 8.2, "3. Retrieve Active Contract & Monthly Billing",
            "Loads base rental rate, prior dues, and payment schedule")
    arrow(ax, cx, 47.9, cx, 51.2)

    # Decision: overdue?  -> YES routes right to penalty box, then rejoins
    decision(ax, cx, 57.0, 20, 8.6, "Is Account\nOverdue?")
    process(ax, pen_cx, 57.0, 18, 7.6, "Apply Penalty Surcharge",
            "From municipal grace period", hfs=8.8)
    arrow(ax, cx + 10, 57.0, pen_cx - 9, 57.0, label="YES",
          lx=(cx + 10 + pen_cx - 9) / 2, ly=55.2)
    polyline_arrow(ax, [(pen_cx, 60.8), (pen_cx, 66.0), (cx, 66.0), (cx, 68.4)])
    arrow(ax, cx, 61.3, cx, 68.4, label="NO", lx=cx - 3.6, ly=64.8)

    process(ax, cx, 74.0, bw, 8.2, "4. Display Total Balance & Applicable Charges",
            "Itemizes rental fee, penalty surcharges, and total amount due")
    arrow(ax, cx, 78.1, cx, 80.6)

    terminator(ax, cx, 83.0, 18, 4.6, "END")

    fig.savefig(out, dpi=DPI)
    plt.close(fig)


# ---- UML class-diagram primitives ----
def class_box(ax, x0, y0, w, stereotype, name, attrs, ops, hfs=9.2,
              afs=6.8, ofs=6.8):
    """Draw a UML class box anchored at top-left (x0, y0). Returns extents
    (x0, y0, x1, y1)."""
    stereo_h = 2.6 if stereotype else 0.0
    name_h = 3.7
    sep = 0.8
    line_h = 2.1
    attr_h = line_h * len(attrs)
    op_h = line_h * len(ops)
    total_h = stereo_h + name_h + (sep + attr_h if attrs else 0) + \
        (sep + op_h if ops else 0) + 1.1

    x1, y1 = x0 + w, y0 + total_h
    ax.add_patch(Rectangle((x0, y0), w, total_h, linewidth=1.4,
                 edgecolor=INK, facecolor=WHITE, zorder=2))

    y = y0
    if stereotype:
        ax.text((x0 + x1) / 2, y + stereo_h / 2 + 0.4, "«%s»" % stereotype,
                ha='center', va='center', fontsize=afs - 0.4, style='italic',
                family=SERIF, color=MIDGRAY, zorder=3)
        y += stereo_h
        ax.plot([x0, x1], [y, y], color=INK, lw=1.0, zorder=3)
    # name
    ax.text((x0 + x1) / 2, y + name_h / 2 + 0.2, name, ha='center', va='center',
            fontsize=hfs, fontweight='bold', family=SERIF, color=INK, zorder=3)
    y += name_h
    ax.plot([x0, x1], [y, y], color=INK, lw=1.2, zorder=3)
    # attributes
    if attrs:
        y += sep
        for a in attrs:
            ax.text(x0 + 1.2, y + line_h / 2, a, ha='left', va='center',
                    fontsize=afs, family=SERIF, color=GRAY, zorder=3)
            y += line_h
        ax.plot([x0, x1], [y, y], color=INK, lw=1.0, zorder=3)
    # operations
    if ops:
        y += sep
        for o in ops:
            ax.text(x0 + 1.2, y + line_h / 2, o, ha='left', va='center',
                    fontsize=ofs, family=SERIF, color=GRAY, zorder=3)
            y += line_h
    return (x0, y0, x1, y1)


def edge_point(ext, side):
    x0, y0, x1, y1 = ext
    return {
        'l': (x0, (y0 + y1) / 2),
        'r': (x1, (y0 + y1) / 2),
        't': ((x0 + x1) / 2, y0),
        'b': ((x0 + x1) / 2, y1),
    }[side]


def relation(ax, ext_a, side_a, ext_b, side_b, label=None, mult_a=None,
             mult_b=None, dashed=False, lfs=6.6):
    """Draw a straight association between two class boxes with optional
    label and end multiplicities."""
    pa = edge_point(ext_a, side_a)
    pb = edge_point(ext_b, side_b)
    style = (0, (4, 3)) if dashed else 'solid'
    ax.plot([pa[0], pb[0]], [pa[1], pb[1]], color=GRAY, lw=1.2,
            linestyle=style, zorder=1)
    # multiplicity labels near each endpoint
    if mult_a:
        ax.text(pa[0] + (1.4 if side_a in 'rb' else -1.4),
                pa[1] - 1.0, mult_a, ha='center', va='center', fontsize=lfs,
                family=SERIF, color=GRAY, zorder=3,
                bbox=dict(boxstyle='round,pad=0.05', fc=WHITE, ec='none'))
    if mult_b:
        ax.text(pb[0] + (1.4 if side_b in 'rb' else -1.4),
                pb[1] - 1.0, mult_b, ha='center', va='center', fontsize=lfs,
                family=SERIF, color=GRAY, zorder=3,
                bbox=dict(boxstyle='round,pad=0.05', fc=WHITE, ec='none'))
    if label:
        mx, my = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
        ax.text(mx, my, label, ha='center', va='center', fontsize=lfs,
                family=SERIF, style='italic', color=GRAY, zorder=3,
                bbox=dict(boxstyle='round,pad=0.12', fc=WHITE, ec=BORDER))


def footer_note(ax, text, y=82.4, sub=None):
    ax.plot([8, W - 8], [y - 2.4, y - 2.4], color=BORDER, lw=0.8)
    ax.text(W / 2, y, text, ha='center', va='center', fontsize=6.5,
            family=SERIF, style='italic', color=MIDGRAY)


def stack(ax, x0, w, top, bottom, specs, gap=2.4):
    """Place class boxes top-to-bottom in a column between `top` and `bottom`,
    auto-distributing extra space as equal gaps. Returns {name: extents}."""
    boxes = {}
    heights = []
    for stereo, name, attrs, ops in specs:
        h = (2.6 if stereo else 0.0) + 3.7 + (0.8 + 2.1 * len(attrs) if attrs else 0) \
            + (0.8 + 2.1 * len(ops) if ops else 0) + 1.1
        heights.append(h)
    n = len(specs)
    total = sum(heights)
    avail = bottom - top
    g = max(gap, (avail - total) / max(1, n - 1)) if n > 1 else 0
    y = top
    for (stereo, name, attrs, ops), h in zip(specs, heights):
        boxes[name] = class_box(ax, x0, y, w, stereo, name, attrs, ops)
        y += h + g
    return boxes


# ===========================================================================
# FIGURE 3.4a - CLASS DIAGRAM: ADMINISTRATOR DOMAIN
# ===========================================================================
def build_class_admin(out):
    fig, ax = new_canvas()

    LW = 25.0
    cL, cR = 4.0, 33.0
    TOP, BOT = 5.0, 80.0

    left = stack(ax, cL, LW, TOP, BOT, [
        ("Django Auth Model", "User",
         ["- id: BigAutoField [PK]", "- username: CharField [UQ]",
          "- is_staff: BooleanField", "- is_superuser: BooleanField"],
         ["+ __str__(): str"]),
        ("RBAC Profile", "UserProfile",
         ["- id: BigAutoField [PK]", "- user: OneToOneField [FK]",
          "- role: CharField [admin|...]", "- must_change_password: Boolean"],
         ["+ get_role_display(): str", "+ __str__(): str"]),
        ("Global Configuration", "SystemSetting",
         ["- id: BigAutoField [PK]", "- municipality_name: CharField",
          "- penalty_type: CharField", "- grace_period: PositiveInt"],
         ["+ __str__(): str"]),
    ])

    right = stack(ax, cR, LW, TOP, BOT, [
        ("Physical Asset", "Stall",
         ["- id: BigAutoField [PK]", "- stall_number: CharField [UQ]",
          "- monthly_rate: DecimalField", "- status: CharField [Vacant|Occupied]"],
         ["+ __str__(): str"]),
        ("Lease Agreement", "RentalContract",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- stall: ForeignKey [FK]", "- status: CharField [Active]"],
         ["\u00abconstraint\u00bb unique_active_contract_per_stall"]),
        ("Penalty Rule", "PenaltySetting",
         ["- id: BigAutoField [PK]", "- contract: ForeignKey [FK]",
          "- penalty_value: DecimalField", "- is_active: BooleanField"],
         ["+ __str__(): str"]),
    ])

    # ---- Clean, non-crossing associations ----
    relation(ax, left['User'], 'b', left['UserProfile'], 't', mult_a="1", mult_b="1")
    relation(ax, left['UserProfile'], 'b', left['SystemSetting'], 't')
    relation(ax, right['Stall'], 'b', right['RentalContract'], 't', mult_a="1", mult_b="*")
    relation(ax, right['RentalContract'], 'b', right['PenaltySetting'], 't', mult_a="1", mult_b="*")
    # single cross-gutter governance association (stays in central gutter)
    relation(ax, left['UserProfile'], 'r', right['Stall'], 'l',
             label="\u00b7administers\u00b7", dashed=True)

    fig.savefig(out, dpi=DPI)
    plt.close(fig)


# ===========================================================================
# FIGURE 3.4b - CLASS DIAGRAM: MARKET COLLECTOR DOMAIN
# ===========================================================================
def build_class_collector(out):
    fig, ax = new_canvas()

    LW = 25.0
    cL, cR = 4.0, 33.0
    TOP, BOT = 5.0, 80.0

    left = stack(ax, cL, LW, TOP, BOT, [
        ("Stallholder Entity", "Tenant",
         ["- id: BigAutoField [PK]", "- tenant_id: CharField [UQ]",
          "- full_name: CharField", "- status: CharField [Active]"],
         ["+ __str__(): str"]),
        ("Monthly Obligation", "Billing",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- rental_amount: DecimalField", "- total_due: DecimalField",
          "- balance: DecimalField"],
         ["\u00abunique\u00bb tenant+stall+month+year"]),
        ("Collection Receipt", "Payment",
         ["- id: BigAutoField [PK]", "- receipt_number: CharField [UQ]",
          "- amount_paid: DecimalField", "- payment_method: CharField",
          "- official_receipt_no: CharField"],
         ["+ __str__(): str"]),
    ])

    right = stack(ax, cR, LW, TOP, BOT, [
        ("Lease Agreement", "RentalContract",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- stall: ForeignKey [FK]", "- monthly_rent: DecimalField",
          "- status: CharField [Active]"],
         ["\u00abconstraint\u00bb unique_active_contract_per_stall"]),
        ("Financial Ledger", "TenantLedger",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- debit: DecimalField", "- credit: DecimalField",
          "- balance: DecimalField"],
         ["+ __str__(): str"]),
        ("Reminder Notice", "Notice",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- notice_type: CharField", "- notice_number: CharField [UQ]",
          "- is_served: BooleanField"],
         ["+ __str__(): str"]),
    ])

    # ---- Clean associations ----
    relation(ax, left['Tenant'], 'b', left['Billing'], 't', mult_a="1", mult_b="*")
    relation(ax, left['Billing'], 'b', left['Payment'], 't', mult_a="1", mult_b="*")
    relation(ax, right['RentalContract'], 'b', right['TenantLedger'], 't', mult_a="1", mult_b="*")
    relation(ax, right['TenantLedger'], 'b', right['Notice'], 't', mult_a="1", mult_b="*")
    # cross-gutter
    relation(ax, left['Billing'], 'r', right['RentalContract'], 'l', mult_a="*", mult_b="1")
    relation(ax, left['Payment'], 'r', right['TenantLedger'], 'l', label="\u00b7posts to\u00b7")

    fig.savefig(out, dpi=DPI)
    plt.close(fig)


# ===========================================================================
# FIGURE 3.4c - CLASS DIAGRAM: TENANT SELF-SERVICE DOMAIN
# ===========================================================================
def build_class_tenant(out):
    fig, ax = new_canvas()

    LW = 25.0
    cL, cR = 4.0, 33.0
    TOP, BOT = 5.0, 80.0

    left = stack(ax, cL, LW, TOP, BOT, [
        ("Django Auth Model", "User",
         ["- id: BigAutoField [PK]", "- username: CharField [UQ]",
          "- is_active: BooleanField"],
         ["+ __str__(): str"]),
        ("Stallholder Entity", "Tenant",
         ["- id: BigAutoField [PK]", "- user: OneToOneField [FK]",
          "- full_name: CharField", "- business_name: CharField",
          "- status: CharField [Active]"],
         ["+ __str__(): str"]),
        ("Physical Asset", "Stall",
         ["- id: BigAutoField [PK]", "- stall_number: CharField [UQ]",
          "- monthly_rate: DecimalField", "- status: CharField [Occupied]"],
         ["+ __str__(): str"]),
    ])

    right = stack(ax, cR, LW, TOP, BOT, [
        ("Lease Agreement", "RentalContract",
         ["- id: BigAutoField [PK]", "- tenant: ForeignKey [FK]",
          "- stall: ForeignKey [FK]", "- status: CharField [Active]"],
         ["\u00abconstraint\u00bb unique_active_contract_per_stall"]),
        ("Monthly Obligation", "Billing",
         ["- id: BigAutoField [PK]", "- contract: ForeignKey [FK]",
          "- total_due: DecimalField", "- balance: DecimalField",
          "- status: CharField [Paid|Unpaid]"],
         ["+ __str__(): str"]),
        ("Collection Receipt", "Payment",
         ["- id: BigAutoField [PK]", "- receipt_number: CharField [UQ]",
          "- amount_paid: DecimalField", "- payment_date: DateField"],
         ["+ __str__(): str"]),
    ])

    # ---- Clean associations ----
    relation(ax, left['User'], 'b', left['Tenant'], 't', mult_a="1", mult_b="1")
    relation(ax, left['Tenant'], 'b', left['Stall'], 't')
    relation(ax, right['RentalContract'], 'b', right['Billing'], 't', mult_a="1", mult_b="*")
    relation(ax, right['Billing'], 'b', right['Payment'], 't', mult_a="1", mult_b="*")
    # cross-gutter
    relation(ax, left['Stall'], 'r', right['RentalContract'], 'l', mult_a="1", mult_b="*")

    fig.savefig(out, dpi=DPI)
    plt.close(fig)


# ---- Use-case diagram primitives ----
def actor(ax, cx, cy, label_lines, scale=1.0, fs=9.0):
    """Draw a UML stick-figure actor centered at (cx, cy) with a label beneath."""
    s = scale
    head_r = 1.5 * s
    head_cy = cy - 6.0 * s
    ax.add_patch(plt.Circle((cx, head_cy), head_r, fill=False, lw=1.7,
                 edgecolor=INK, zorder=3))
    body_top = head_cy + head_r
    body_bot = body_top + 7.0 * s
    ax.plot([cx, cx], [body_top, body_bot], color=INK, lw=1.7, zorder=3)
    arm_y = body_top + 2.6 * s
    ax.plot([cx - 4.2 * s, cx + 4.2 * s], [arm_y, arm_y], color=INK, lw=1.7,
            zorder=3)
    leg_bot = body_bot + 5.0 * s
    ax.plot([cx, cx - 3.6 * s], [body_bot, leg_bot], color=INK, lw=1.7, zorder=3)
    ax.plot([cx, cx + 3.6 * s], [body_bot, leg_bot], color=INK, lw=1.7, zorder=3)
    # label
    ly = leg_bot + 2.2 * s
    for i, line in enumerate(label_lines):
        ax.text(cx, ly + i * 2.6 * s, line, ha='center', va='center',
                fontsize=fs, fontweight='bold', family=SERIF, color=INK, zorder=3)
    return (cx, head_cy - head_r, leg_bot)


def usecase(ax, cx, cy, w, h, text, fs=8.4):
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                 boxstyle="round,pad=0,rounding_size=%.2f" % (h / 2),
                 linewidth=1.5, edgecolor=INK, facecolor=WHITE, zorder=3))
    ax.text(cx, cy, text, ha='center', va='center', fontsize=fs,
            family=SERIF, color=INK, zorder=4)


def system_boundary(ax, x0, y0, x1, y1, title):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, linewidth=1.5,
                 edgecolor=INK, facecolor=PANEL, zorder=1))
    ax.text((x0 + x1) / 2, y0 + 3.2, title, ha='center', va='center',
            fontsize=8.4, fontweight='bold', family=SERIF, color=INK, zorder=2)


def actor_link(ax, ax_c, ay, uc_cx, uc_cy, uc_w):
    """Line from actor connection point to the left edge of a use case."""
    x1 = uc_cx - uc_w / 2
    ax_line = FancyArrowPatch((ax_c, ay), (x1, uc_cy), arrowstyle='-',
                        mutation_scale=12, linewidth=1.2, color=GRAY,
                        shrinkA=0, shrinkB=0, zorder=2)
    ax.add_patch(ax_line)


def build_usecase(out, role_title, subtitle, actor_lines, boundary_title,
                  cases, footer):
    fig, ax = new_canvas()

    # actor on the left, vertically centered on the page
    a_cx = 11.0
    a_cy = 42.0
    actor(ax, a_cx, a_cy, actor_lines, scale=1.2, fs=9.4)
    conn_y = a_cy  # connection point at torso center

    # system boundary on the right, filling the page height
    bx0, bx1 = 22.0, W - 4.0
    by0, by1 = 4.0, 81.0
    system_boundary(ax, bx0, by0, bx1, by1, boundary_title)

    # stack use cases inside the boundary
    n = len(cases)
    inner_top = by0 + 6.5
    inner_bot = by1 - 3.0
    uc_w = 30.0
    uc_h = 6.8
    uc_cx = (bx0 + bx1) / 2
    span = inner_bot - inner_top
    step = span / n
    ys = [inner_top + step * (i + 0.5) for i in range(n)]
    for text, cy in zip(cases, ys):
        usecase(ax, uc_cx, cy, uc_w, uc_h, text, fs=8.6)
        actor_link(ax, a_cx + 1.0, conn_y, uc_cx, cy, uc_w)

    fig.savefig(out, dpi=DPI)
    plt.close(fig)


# ===========================================================================
# FIGURE 3.5a/b/c - USE CASE DIAGRAMS (one per role)
# ===========================================================================
def build_usecase_admin(out):
    build_usecase(out,
        "USE CASE DIAGRAM: ADMINISTRATOR ROLE",
        "Role-Specific Functional Boundaries & Core Use Cases for Public Market Administration",
        ["Administrator", "(Market Admin /", "Superuser)"],
        "Administrator Subsystem",
        ["Manage User Accounts & RBAC Roles",
         "Configure System Settings & Penalty Rules",
         "Manage Market Sections, Stall Types & Stalls",
         "Register Tenants & Approve Rental Contracts",
         "Monitor Overdue Accounts & Delinquencies",
         "Generate Periodic Collection Reports",
         "Inspect System-Wide Audit Logs"],
        "\u00absecurity constraint\u00bb Every Administrator use case is protected by the "
        "@admin_required decorator and superuser access.")


def build_usecase_collector(out):
    build_usecase(out,
        "USE CASE DIAGRAM: MARKET COLLECTOR ROLE",
        "Role-Specific Functional Boundaries & Transactions for Market Collectors and Cashiers",
        ["Market Collector", "(Collector /", "Cashier)"],
        "Market Collector Subsystem",
        ["Search & Verify Tenant Account",
         "Check Outstanding Balance & Surcharges",
         "Process Rental Payment (Full / Partial)",
         "Issue Official Receipt (OR) Number",
         "Post Transaction to Tenant Ledger",
         "Generate Daily Collection Summary",
         "Issue Payment Reminder Notices"],
        "\u00absecurity constraint\u00bb Collector actions require @collector_required; each "
        "transaction is permanently stamped with collected_by.")


def build_usecase_tenant(out):
    build_usecase(out,
        "USE CASE DIAGRAM: TENANT / STALLHOLDER ROLE",
        "Role-Specific Functional Boundaries & Read-Only Use Cases for the Self-Service Portal",
        ["Tenant /", "Stallholder", "(Market Vendor)"],
        "Tenant Self-Service Portal",
        ["Log In & Update Temporary Password",
         "View Personal Profile & Stall Details",
         "View Monthly Billing Statements",
         "Check Real-Time Balance & Applicable Dues",
         "Review Chronological Payment History",
         "View Statement of Account (Tenant Ledger)",
         "Receive & Acknowledge Municipal Notices"],
        "\u00absecurity constraint\u00bb The Tenant portal is read-only and tenant-isolated; "
        "queries are filtered to the signed-in tenant's own records.")


if __name__ == '__main__':
    build_activity('_docx_check/gen/fig_activity.png')
    build_class_admin('_docx_check/gen/fig_class_admin.png')
    build_class_collector('_docx_check/gen/fig_class_collector.png')
    build_class_tenant('_docx_check/gen/fig_class_tenant.png')
    build_usecase_admin('_docx_check/gen/fig_usecase_admin.png')
    build_usecase_collector('_docx_check/gen/fig_usecase_collector.png')
    build_usecase_tenant('_docx_check/gen/fig_usecase_tenant.png')
    print("done")
