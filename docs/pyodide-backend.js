// GitHub Pages only (added to the page by scripts/build_pages.py): runs me_toolbox in the browser.
// no-cache: revalidate with the server so a new deploy shows up without a hard refresh
const getJSON = url => fetch(url, { cache: "no-cache" }).then(r => r.json());
window.calcSpecs = getJSON("specs.json");  // the page draws its forms from this right away
const libraryFiles = getJSON("me_toolbox.json");  // downloads while Python starts
window.calcReady = (async () => {
  const t0 = performance.now(), mark = what => console.info(`startup ${what}: ${Math.round(performance.now() - t0)} ms`);
  const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/" });
  await pyodide.loadPackage(["numpy", "sympy", "mpmath"]);
  mark("python and packages");
  for (const [rel, text] of Object.entries(await libraryFiles)) {
    const path = "/home/pyodide/me_toolbox/" + rel;
    pyodide.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    pyodide.FS.writeFile(path, text);
  }
  pyodide.runPython('import sys; sys.path.insert(0, "/home/pyodide")');
  const bridge = pyodide.pyimport("me_toolbox.web.pages_bridge");
  mark("ready");
  return { run: (id, values) => JSON.parse(bridge.run_calc(id, JSON.stringify(values))) };
})();
