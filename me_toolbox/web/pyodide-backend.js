// GitHub Pages only (added to the page by scripts/build_pages.py): runs me_toolbox in the browser.
window.calcReady = (async () => {
  const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/" });
  await pyodide.loadPackage(["numpy", "sympy", "mpmath"]);
  // copy the library files (listed by the build) into Pyodide's virtual file system
  const files = await (await fetch("me_toolbox/files.json")).json();
  for (const rel of files) {
    const path = "/home/pyodide/me_toolbox/" + rel;
    pyodide.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    pyodide.FS.writeFile(path, new Uint8Array(await (await fetch("me_toolbox/" + rel)).arrayBuffer()));
  }
  pyodide.runPython('import sys; sys.path.insert(0, "/home/pyodide")');
  const bridge = pyodide.pyimport("me_toolbox.web.pages_bridge");
  return {
    specs: JSON.parse(bridge.specs_json()),
    run: (id, values) => JSON.parse(bridge.run_calc(id, JSON.stringify(values))),
  };
})();
