// GitHub Pages only (added to the page by scripts/build_pages.py): runs me_toolbox in the browser.
window.calcReady = (async () => {
  const t0 = performance.now(), mark = what => console.info(`startup ${what}: ${Math.round(performance.now() - t0)} ms`);
  const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/" });
  mark("python");
  await pyodide.loadPackage(["numpy", "sympy", "mpmath"]);
  mark("packages");
  // no-cache: revalidate with the server so a new deploy shows up without a hard refresh
  // copy the library files (listed by the build) into Pyodide's virtual file system
  const files = await (await fetch("me_toolbox/files.json", { cache: "no-cache" })).json();
  for (const rel of files) {
    const path = "/home/pyodide/me_toolbox/" + rel;
    pyodide.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    pyodide.FS.writeFile(path, new Uint8Array(await (await fetch("me_toolbox/" + rel, { cache: "no-cache" })).arrayBuffer()));
  }
  mark("library files");
  pyodide.runPython('import sys; sys.path.insert(0, "/home/pyodide")');
  pyodide.runPython("import numpy"); mark("import numpy");
  pyodide.runPython("import sympy"); mark("import sympy");
  const bridge = pyodide.pyimport("me_toolbox.web.pages_bridge");
  mark("import me_toolbox");
  return {
    specs: JSON.parse(bridge.specs_json()),
    run: (id, values) => JSON.parse(bridge.run_calc(id, JSON.stringify(values))),
  };
})();
