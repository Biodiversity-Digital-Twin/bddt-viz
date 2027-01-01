"""What a visitor does first: load the page, find a layer, switch it on, share the view."""
import json, subprocess

import pytest
from conftest import ROOT

ROWS = json.loads((ROOT / "data/reference.json").read_text())["rows"]
BOX = "#lyrList .lwrap[data-id='{}'] input[type=checkbox]"
CARBON = ["ref_carbon_ssp126", "ref_carbon_ssp585"]
AXE = "https://cdn.jsdelivr.net/npm/axe-core@4.10.2/axe.min.js"


def on_ids(page):
    return set(page.evaluate("vizController.listLayers().map(l=>l.id)"))


def expand(page):
    page.click("#lyrExpand")


def test_published_files_exist():
    """reference.json may only name data files that are committed: Pages publishes nothing else."""
    tracked = set(subprocess.run(["git", "ls-files", "data"], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.splitlines())
    named = set()

    def walk(v):
        if isinstance(v, dict):
            [walk(x) for x in v.values()]
        elif isinstance(v, list):
            [walk(x) for x in v]
        elif isinstance(v, str) and v.startswith("data/") and "{" not in v and " " not in v:
            named.add(v)
    walk(ROWS)
    assert named and not named - tracked, sorted(named - tracked)


@pytest.mark.parametrize("size", [(1440, 840), (1024, 768), (390, 844)])
def test_every_layer_is_listed(open_page, size):
    page = open_page(width=size[0], height=size[1])
    expand(page)
    ids = set(page.eval_on_selector_all("#lyrList .lwrap[data-id]", "e=>e.map(x=>x.dataset.id)"))
    assert {r["id"] for r in ROWS} <= ids
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def test_panel_buttons_reachable_on_a_phone(open_page):
    page = open_page(width=390, height=844)
    page.click("#lyrFilterBtn", timeout=3000)          # fails if something covers it
    page.click("[data-close=layerPanel]", timeout=3000)


def test_embed_loads(open_page):
    page = open_page("?embed=1", 520, 600)
    assert page.locator("#layerPanel").is_visible()


def test_layers_switch_on_and_off(open_page):
    page = open_page()
    expand(page)
    for i in CARBON:
        page.check(BOX.format(i))
        page.wait_for_function("i=>vizController.listLayers().some(l=>l.id===i)", arg=i)
    assert on_ids(page) == set(CARBON)
    assert page.inner_text("#onCount") == "2 on"
    assert page.locator("#legendBody").inner_text().strip()
    page.click("#clearBtn")
    page.wait_for_function("vizController.listLayers().length===0")


def test_permalink_restores_the_view(open_page):
    page = open_page()
    expand(page)
    page.check(BOX.format(CARBON[0]))
    page.wait_for_function("vizController.listLayers().length===1")
    link = page.evaluate("vizController.permalink()")
    other = open_page("#" + link.split("#", 1)[1])
    other.wait_for_function("vizController.listLayers().length===1", timeout=20000)
    assert on_ids(other) == {CARBON[0]}


def test_search_filter_and_collapse(open_page):
    page = open_page()
    page.fill("#lyrSearch", "elephant")
    names = page.eval_on_selector_all("#lyrList .lwrap[data-id] .ln", "e=>e.map(x=>x.textContent)")
    assert names and len(names) < len(ROWS)
    page.click("#lyrSearchX")
    page.click("#catTabs [data-c='what-next']")
    expand(page)
    ids = page.eval_on_selector_all("#lyrList .lwrap[data-id]", "e=>e.map(x=>x.dataset.id)")
    assert set(ids) == {r["id"] for r in ROWS if r["cat"] == "what-next"}
    page.click("#lyrCollapse")
    assert page.locator("#lyrList .lwrap[data-id]:visible").count() == 0
    page.click("#lyrFilterBtn")
    assert page.locator("#lyrFilter").is_hidden()
    page.click("[data-close=layerPanel]")
    assert "closed" in page.get_attribute("#layerPanel", "class")
    page.click("[data-tool=layerPanel]")
    assert "closed" not in page.get_attribute("#layerPanel", "class")


def test_time_rows_set_the_year(open_page):
    page = open_page()
    expand(page)
    page.check(BOX.format("ref_edv3_agb"))
    page.wait_for_function("vizController.listLayers().length===1")
    page.click("#tbExp")
    year = page.locator(".ld-c[data-u='year']", has_text="2005")
    assert year.locator(".dots b").count() == 1        # the layer has data that year
    year.click()
    assert "2005" in json.dumps(page.evaluate("vizController.getState().time"))


def test_accessible_names(open_page):
    """Every control has a name a screen reader can say (WCAG 1.3.1, 4.1.2)."""
    page = open_page()
    expand(page)
    page.check(BOX.format(CARBON[0]))
    page.wait_for_function("vizController.listLayers().length===1")
    page.evaluate(page.request.get(AXE).text() + ";0")
    bad = page.evaluate("""axe.run(document,{runOnly:['label','button-name','link-name','select-name',
        'aria-valid-attr-value']}).then(r=>r.violations.flatMap(v=>v.nodes.map(n=>v.id+' '+n.html.slice(0,120))))""")
    assert not bad, bad


def panel_width(page):
    return page.evaluate("document.getElementById('layerPanel').getBoundingClientRect().width")


def drag_grip(page, dx):
    box = page.locator("#mpGrip").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + 200
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=6)
    page.mouse.up()


@pytest.mark.parametrize("width", [1440, 900])
def test_panel_resizes(open_page, width):
    """The grip widens the panel, also under 980 px where a fixed width once made it a no-op."""
    page = open_page(width=width)
    before = panel_width(page)
    drag_grip(page, 80)
    assert panel_width(page) >= before + 70


def test_panel_width_is_remembered(open_page):
    page = open_page()
    drag_grip(page, 120)
    w = panel_width(page)
    page.reload()
    page.wait_for_function("document.querySelectorAll('#lyrList .lwrap').length>5")
    assert abs(panel_width(page) - w) <= 1


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_text_contrast(open_page, theme):
    """Small text meets WCAG AA (4.5:1) on the panel, the expanded time bar and the map controls."""
    page = open_page()
    if theme == "light":
        page.click("#themeBtn")
    page.check(BOX.format("ref_edv3_agb"))
    page.wait_for_function("vizController.listLayers().length===1")
    page.click("#tbExp")
    page.evaluate(page.request.get(AXE).text() + ";0")
    bad = page.evaluate("""axe.run(document,{runOnly:['color-contrast']})
        .then(r=>r.violations.flatMap(v=>v.nodes.map(n=>n.target.join(' ')+' '+(n.any[0]||{}).message)))""")
    assert not bad, bad[:10]


def test_tmf_falls_back_to_the_copy(open_page):
    """JRC's WMS answers nothing here (the stub 404s it), as in December 2026: the TMF layer is
    drawn from data/tmf/ instead, says so, and a click still names the class."""
    page = open_page()
    copy = []
    page.on("response", lambda r: "/data/tmf/" in r.url and copy.append(r.status))
    page.evaluate("vizController.showLayers(['ref_tmf_annual_change'],{mode:'replace'})")
    page.evaluate("vizController.setTime({instant:'2012-07-01'})")
    page.evaluate("vizController.setView({bbox:[24.7,0.3,25.5,0.9]})")
    page.wait_for_function("(document.getElementById('mmToast')||{}).textContent?.includes(\"BDDT's copy\")",
                           timeout=30000)
    page.wait_for_function("document.getElementById('hudVal').textContent.includes('point at the map')")
    page.click("[data-close=layerPanel]")
    page.mouse.click(720, 420)
    page.wait_for_function("/forest|Deforested|water|regrowth/.test(document.getElementById('hudVal').textContent)",
                           timeout=30000)
    assert copy and all(s in (200, 206) for s in copy)
