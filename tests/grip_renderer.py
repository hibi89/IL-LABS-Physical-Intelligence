"""Independent closed-form R1 checks on the actual sales ZIP, no fixture CSV."""
from pathlib import Path
import json, sys, zipfile
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]).resolve()


def reference(k, force):
    t = 0.0009 * k
    # Integrate the 2 m/s², 0, -2 m/s² carriage acceleration steps.
    lift = 1000 * sum(sign * max(0, t-start)**2
                      for sign, start in [(1, 0), (-1, .125), (-1, .375), (1, .5)])
    slip = 0
    if force == 10:  # reaches 12 mm before first acceleration change
        slip = min(12, 1905*t*t)
    if force == 14:  # relative acceleration +0.61 then -1.39 until rest
        u = min(t, .125)
        v = min(max(t-.125, 0), .61*.125/1.39)
        slip = 1000*(.305*u*u + .61*u*v - .695*v*v)
    jaw = force/2
    if force == 24.3:
        jaw *= .65 + .35*min(t/.3, 1)
    return t, lift, slip, jaw


def check(browser, folder, mode, name):
    page = browser.new_page(offline=True, viewport={"width": 1460, "height": 940})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.set_default_timeout(15000)
    page.goto((folder / "IL-GRIP.html").as_uri())
    assert page.get_attribute("#scene", "data-mode") == mode
    worst = 0
    for force in (15, 14, 10, 24.3):
        params = dict(mass=.5, mu=.4, area=400, cap=38, force=force, max=50,
                      speed=.25, acc=2, travel=12, seed=11601, initial=100,
                      ramp=50, kinetic=100, gain=1, cruise=.25, hold=.4,
                      dm=5, du=20, df=5, step=.1)
        if force == 24.3:
            params.update(initial=65, ramp=300)
        project = dict(version="IL-GRIP-10", p=params, geometry=[80, 0],
                       name="R1", item="", baseline=None, baselineItem="")
        page.evaluate("document.querySelector('#status').textContent=''")
        page.set_input_files("#file", dict(name="project.json", mimeType="application/json",
                                           buffer=json.dumps(project).encode()))
        page.wait_for_function("document.querySelector('#status').textContent.includes('불러왔')")
        frames = page.evaluate("Array.from({length:1001}, (_,k)=>gripFrame(k))")
        for k, f in enumerate(frames):
            expected = reference(k, force)
            err = max(abs(f[key]-val) for key,val in zip(("t","lift","slip","force"),expected))
            assert err < 1e-8 and f["detached"] == (expected[2] == 12), (force,k,f,expected)
            if not f["detached"]:
                assert abs(f["down"]-2*expected[2]) < 1e-8
            worst = max(worst, err)
        for k in ([88,89,260,88] if force == 10 else [0,100,334,1000]):
            page.eval_on_selector("#progress","(s,k)=>{s.value=k;s.dispatchEvent(new Event('input'))}", k)
            slip = reference(k,force)[2]
            assert page.get_attribute("#scene","data-contact") == str(slip < 12).lower()
            state = page.inner_text("#state")
            assert ("공칭 이탈" if slip == 12 else f"{slip:.2f} mm" if slip else "공칭 유지") in state
        if force == 14:
            page.locator(".stage").screenshot(path=out/f"{name}-slip.png")
            page.click("#inspectPad")
            page.locator(".stage").screenshot(path=out/f"{name}-contact.png")
            page.click("#home")
    page.click("#rate")
    assert page.inner_text("#rate") == "0.25×"
    assert not errors, errors
    print(name, mode, "4004 states, 16 seeks OK, max absolute numeric error",worst,flush=True)


with TemporaryDirectory(dir=out) as temp, zipfile.ZipFile(out/"IL-GRIP-1.0-R3.zip") as z, sync_playwright() as api:
    root = Path(temp)
    z.extractall(root)
    license_text = (root/"Three-LICENSE.txt").read_text("utf8")
    assert "three.js authors" in license_text and license_text in (root/"IL-GRIP.html").read_text("utf8")
    for channel, mode in [("chrome","WebGL2"), ("msedge","WebGL2"), ("chrome","2D")]:
        browser = api.chromium.launch(channel=channel, args=["--disable-webgl"] if mode=="2D" else [])
        check(browser, root, mode, channel+mode)
        browser.close()
