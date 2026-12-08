"use strict";

const viewer = document.getElementById("viewer");
const data = JSON.parse(document.getElementById("figure-data").textContent);
const colors = ["#285e9d", "#22845b", "#bb413c"];
const number = new Intl.NumberFormat("en", { maximumSignificantDigits: 5 });

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function newChart(label) {
  const canvas = element("canvas");
  canvas.width = 660;
  canvas.height = 400;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", label);
  return canvas;
}

function selectField(title, options) {
  const label = element("label", title);
  const select = element("select");
  select.setAttribute("aria-label", title);
  for (const option of options) select.add(element("option", option));
  label.append(select);
  return { label, select };
}

function extent(values) {
  let low = Infinity;
  let high = -Infinity;
  for (const value of values) {
    low = Math.min(low, value);
    high = Math.max(high, value);
  }
  const expansion = (high - low) * .06 || .5;
  return [low - expansion, high + expansion];
}

function scatter(canvas, points, xTitle, yTitle, selected = -1, labels = []) {
  const context = canvas.getContext("2d");
  const left = 76;
  const right = canvas.width - 22;
  const top = 20;
  const bottom = canvas.height - 68;
  const [x0, x1] = extent(points.map(point => point.x));
  const [y0, y1] = extent(points.map(point => point.y));
  const xp = x => left + (x - x0) / (x1 - x0) * (right - left);
  const yp = y => bottom - (y - y0) / (y1 - y0) * (bottom - top);
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.font = "13px system-ui, sans-serif";
  context.strokeStyle = "#8594a6";
  context.fillStyle = "#24354c";
  context.beginPath();
  context.moveTo(left, top);
  context.lineTo(left, bottom);
  context.lineTo(right, bottom);
  context.stroke();
  context.textAlign = "right";
  for (let i = 0; i <= 5; i++) {
    const value = y0 + (y1 - y0) * i / 5;
    context.fillText(number.format(value), left - 7, yp(value) + 4);
  }
  context.textAlign = "center";
  if (labels.length) {
    labels.forEach((label, i) => context.fillText(label, xp(i), bottom + 20));
  } else {
    for (let i = 0; i <= 5; i++) {
      const value = x0 + (x1 - x0) * i / 5;
      context.fillText(number.format(value), xp(value), bottom + 20);
    }
  }
  context.fillText(xTitle, (left + right) / 2, bottom + 44);
  context.save();
  context.translate(19, (top + bottom) / 2);
  context.rotate(-Math.PI / 2);
  context.fillText(yTitle, 0, 0);
  context.restore();

  const pixels = points.map(point => ({ x: xp(point.x), y: yp(point.y), label: point.label }));
  context.globalAlpha = points.length > 100 ? .55 : .95;
  pixels.forEach(({ x, y }, i) => {
    context.fillStyle = points[i].color;
    if (points.length > 100) {
      context.fillRect(x - 1.5, y - 1.5, 3, 3);
    } else {
      context.beginPath();
      context.arc(x, y, 5, 0, Math.PI * 2);
      context.fill();
    }
  });
  context.globalAlpha = 1;
  if (pixels[selected]) {
    const { x, y } = pixels[selected];
    context.strokeStyle = "#242b35";
    context.lineWidth = 2;
    context.beginPath();
    context.arc(x, y, 7, 0, Math.PI * 2);
    context.stroke();
    context.lineWidth = 1;
  }
  return pixels;
}

function nearest(event, canvas, pixels) {
  const box = canvas.getBoundingClientRect();
  const x = (event.clientX - box.left) * canvas.width / box.width;
  const y = (event.clientY - box.top) * canvas.height / box.height;
  let nearestIndex = -1;
  let distance = 100;
  for (let i = 0; i < pixels.length; i++) {
    const point = pixels[i];
    const dx = (x - point.x) ** 2 + (y - point.y) ** 2;
    if (dx < distance) {
      distance = dx;
      nearestIndex = i;
    }
  }
  return nearestIndex;
}

function mdExplorer() {
  const left = newChart("Basal versus LP mean-difference plot");
  const right = newChart("Expression for the selected gene");
  const scale = selectField("Sample values", ["PDF log-CPM", "Linked author raw counts"]);
  const detail = element("p");
  detail.setAttribute("aria-live", "polite");
  const plots = element("div");
  plots.className = "plots";
  plots.append(left, right);
  const queryLabel = element("label", "Find a gene by ID or historical symbol");
  const query = element("input");
  query.type = "search";
  queryLabel.append(query);
  const results = element("div");
  results.className = "scroll";
  const pagination = element("div");
  pagination.className = "toolbar";
  const previous = element("button", "Previous");
  const next = element("button", "Next");
  const position = element("span");
  pagination.append(previous, position, next);
  viewer.append(scale.label, plots, detail, queryLabel, results, pagination);

  const groupOrder = ["LP", "ML", "Basal"];
  const categories = { "-1": "#2d69b0", "0": "#8f979c", "1": "#b3423f" };
  const points = data.rows.map(row => ({
    x: row.AveExpr, y: row.logFC, color: categories[row.decision],
    label: row.symbol || row.feature_id,
  }));
  let selected = data.rows.findIndex(row => row.feature_id === "12759");
  let pixels = [];
  let page = 0;
  const pageSize = 12;

  function draw() {
    const row = data.rows[selected];
    pixels = scatter(left, points, "Average log-CPM", "TREAT log fold change", selected);
    const isRaw = scale.select.selectedIndex === 1;
    const values = (isRaw ? data.raw_counts : data.expression)[selected];
    const offsets = [0, 0, 0];
    const samplePoints = data.samples.map((sample, index) => {
      const group = groupOrder.indexOf(sample.group);
      const offset = (offsets[group]++ - 1) * .12;
      return { x: group + offset, y: values[index], color: colors[group], label: sample.sample_id };
    });
    const plot = scatter(right, samplePoints, "Cell group", isRaw ? "Integer count" : "Log-CPM",
      -1, groupOrder);
    right.onpointermove = event => {
      const point = plot[nearest(event, right, plot)];
      right.title = point ? point.label : "";
    };
    detail.textContent = [
      row.symbol || row.feature_id, row.feature_id, row.chromosome || "Chromosome unavailable",
      `logFC ${number.format(row.logFC)}`, `BH FDR ${row.FDR.toExponential(4)}`,
    ].join(" · ");
  }

  function showTable() {
    const term = query.value.trim().toLowerCase();
    const matches = data.rows.filter(row =>
      [row.feature_id, row.symbol].some(value => value && String(value).toLowerCase().includes(term)));
    const table = element("table");
    const head = table.createTHead().insertRow();
    for (const label of ["Gene ID", "Symbol", "Chr", "Average log-CPM", "logFC", "BH FDR"]) {
      head.append(element("th", label));
    }
    const body = table.createTBody();
    for (const row of matches.slice(page * pageSize, (page + 1) * pageSize)) {
      const tr = body.insertRow();
      const button = element("button", row.feature_id);
      button.dataset.selected = String(data.rows[selected] === row);
      button.onclick = () => {
        selected = data.rows.indexOf(row);
        draw();
        showTable();
      };
      tr.insertCell().append(button);
      for (const value of [row.symbol, row.chromosome, number.format(row.AveExpr),
        number.format(row.logFC), row.FDR.toExponential(4)]) {
        tr.insertCell().textContent = value || "";
      }
    }
    results.replaceChildren(table);
    position.textContent = `${page + 1} / ${Math.max(1, Math.ceil(matches.length / pageSize))} · ${matches.length} genes`;
    previous.disabled = page === 0;
    next.disabled = (page + 1) * pageSize >= matches.length;
  }
  left.onpointermove = event => {
    const point = pixels[nearest(event, left, pixels)];
    left.title = point ? point.label : "";
  };
  left.onclick = event => {
    const match = nearest(event, left, pixels);
    if (match < 0) return;
    selected = match;
    draw();
    showTable();
  };
  query.oninput = () => { page = 0; showTable(); };
  previous.onclick = () => { page--; showTable(); };
  next.onclick = () => { page++; showTable(); };
  scale.select.onchange = draw;
  draw();
  showTable();
}

function mdsExplorer() {
  const chart = newChart("Leading logFC MDS sample scores");
  const dimensions = data.dimensions.slice(0, 8);
  const labels = dimensions.map(row => String(row.dimension));
  const x = selectField("X dimension", labels);
  const y = selectField("Y dimension", labels);
  const group = selectField("Colour by", ["Cell type", "Sequencing lane"]);
  const variance = element("div");
  variance.className = "toolbar";
  variance.setAttribute("aria-label", "Explained variation by dimension");
  y.select.selectedIndex = 1;
  viewer.append(x.label, y.label, group.label, chart, element("h2", "Explained variation"), variance);
  for (const { dimension, proportion } of dimensions) {
    const button = element("button", `Dim ${dimension} · ${(proportion * 100).toFixed(1)}%`);
    const bar = element("progress");
    bar.max = 1;
    bar.value = proportion;
    bar.setAttribute("aria-hidden", "true");
    button.append(bar);
    button.onclick = () => {
      x.select.selectedIndex = Math.min(dimension - 1, 6);
      y.select.selectedIndex = Math.min(dimension, 7);
      draw();
    };
    variance.append(button);
  }
  const list = element("p");
  viewer.append(list);

  function draw() {
    const by = group.select.selectedIndex ? "lane" : "group";
    const levels = [...new Set(data.scores.map(sample => sample[by]))];
    const points = data.scores.map(sample => ({
      x: sample[`dim${x.select.value}`], y: sample[`dim${y.select.value}`],
      color: colors[levels.indexOf(sample[by])],
      label: `${sample.sample_id} · ${sample.group} · ${sample.lane}`,
    }));
    const pixels = scatter(chart, points, `Leading logFC dim ${x.select.value}`,
      `Leading logFC dim ${y.select.value}`);
    chart.onpointermove = event => {
      const point = pixels[nearest(event, chart, pixels)];
      chart.title = point ? point.label : "";
    };
    list.replaceChildren(...levels.map((level, i) => {
      const label = element("span", `● ${level}　`);
      label.style.color = colors[i];
      return label;
    }));
  }
  x.select.onchange = draw;
  y.select.onchange = draw;
  group.select.onchange = draw;
  draw();
}

if (viewer.parentElement.dataset.view === "md") mdExplorer();
else mdsExplorer();
