// In a new, blank Desmos calculator tab, run this snippet and choose graph-state.json.
;(() => {
  const file = document.createElement('input')
  file.type = 'file'
  file.accept = '.json'
  file.onchange = async () => {
    const graph = JSON.parse(await file.files[0].text())
    Calc.setState(graph, { allowUndo: true })
  }
  file.click()
})()
