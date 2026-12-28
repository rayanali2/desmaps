// Find a drawn control by its label ID, so tests follow the layout.
export function control(graph, id) {
  const row = graph.expressions.list.find((e) => e.id === id)
  const point = /^\((-?[\d.]+),(-?[\d.]+)\)/.exec(row?.latex ?? '')
  if (!point) throw new Error('No fixed control named ' + id)
  return [Number(point[1]), Number(point[2])]
}
