const canvas = document.querySelector("#draw-canvas");
const ctx = canvas.getContext("2d");
const fieldset = document.querySelector("#draw-participants");
const checkboxes = Array.from(fieldset.querySelectorAll("input"));
const count = document.querySelector("#draw-count");
const spin = document.querySelector("#draw-spin");
const pointerCount = document.querySelector("#draw-pointer-count");
const pointers = document.querySelector("#draw-pointers");
const result = document.querySelector("#draw-result");
const colors = ["#285b5b", "#853e42", "#334e7e", "#724e23"];
const fullTurn = 2 * Math.PI;

function selectedParticipants() {
  return checkboxes.flatMap((checkbox) => checkbox.checked
    ? [{ name: checkbox.dataset.name, squad: checkbox.dataset.squad,
        label: checkbox.nextElementSibling.textContent.trim() }]
    : []);
}

function drawWheel(participants, winners = []) {
  const center = canvas.width / 2;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!participants.length) {
    ctx.beginPath();
    ctx.arc(center, center, center - 2, 0, fullTurn);
    ctx.fillStyle = "#ddd";
    ctx.fill();
    return;
  }

  const slice = fullTurn / participants.length;
  const fontSize = Math.min(36, Math.max(14, Math.floor(950 / participants.length)));
  participants.forEach(({ name }, index) => {
    const won = winners.includes(index);
    const start = -Math.PI / 2 + slice * index;
    const middle = start + slice / 2;
    ctx.beginPath();
    ctx.moveTo(center, center);
    ctx.arc(center, center, center - 2, start, start + slice);
    ctx.closePath();
    ctx.fillStyle = won ? "#ffcd58" : colors[index % colors.length];
    ctx.fill();
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 1.5;
    ctx.stroke();

    ctx.save();
    ctx.translate(center, center);
    ctx.rotate(middle);
    const flip = Math.cos(middle) < 0;
    ctx.translate(center - 24, 0);
    if (flip) ctx.rotate(Math.PI);
    ctx.font = `bold ${fontSize}px sans-serif`;
    ctx.textAlign = flip ? "left" : "right";
    ctx.textBaseline = "middle";
    ctx.fillStyle = won ? "#241700" : "white";
    ctx.fillText(name, 0, 0, center - 42);
    ctx.restore();
  });
}

function pointerOffsets(total) {
  const amount = Math.min(Number(pointerCount.value), total);
  return Array.from({ length: amount }, (_, index) => Math.round(index * total / amount));
}

function updateSelection() {
  const participants = selectedParticipants();
  const total = participants.length;
  for (const option of pointerCount.options) {
    option.disabled = Number(option.value) > total;
  }
  pointerCount.disabled = total === 0;
  if (total && Number(pointerCount.value) > total) {
    pointerCount.value = String(total);
  }
  pointers.replaceChildren(...pointerOffsets(total).map((offset) => {
    const copy = markerTemplate.cloneNode(true);
    copy.style.transform = `rotate(${offset * 360 / total}deg)`;
    return copy;
  }));
  count.textContent = `${participants.length} / ${checkboxes.length}명`;
  spin.disabled = participants.length === 0;
  canvas.style.transform = "";
  result.textContent = participants.length ? "" : "추첨할 참가자를 선택하세요.";
  drawWheel(participants);
}

function randomIndex(length) {
  const range = 2 ** 32;
  const limit = range - range % length;
  const sample = new Uint32Array(1);
  do {
    crypto.getRandomValues(sample);
  } while (sample[0] >= limit);
  return sample[0] % length;
}

const markerTemplate = pointers.firstElementChild;
fieldset.addEventListener("change", updateSelection);
pointerCount.addEventListener("change", updateSelection);
spin.addEventListener("click", async () => {
  const participants = selectedParticipants();
  if (!participants.length) return;

  const winner = randomIndex(participants.length);
  const winners = pointerOffsets(participants.length).map((offset) =>
    (winner + offset) % participants.length
  );
  const angle = 360 * (6 - (winner + 0.5) / participants.length);
  fieldset.disabled = true;
  pointerCount.disabled = true;
  spin.disabled = true;
  result.textContent = "추첨 중";
  canvas.style.transform = "rotate(0deg)";
  drawWheel(participants);

  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    await canvas.animate(
      [{ transform: "rotate(0deg)" }, { transform: `rotate(${angle}deg)` }],
      { duration: 4200, easing: "cubic-bezier(0.15, 0.65, 0.15, 1)" }
    ).finished;
  }

  canvas.style.transform = `rotate(${angle}deg)`;
  drawWheel(participants, winners);
  const names = winners.map((index) => {
    const selected = participants[index];
    return `${selected.label}${selected.squad ? ` · ${selected.squad}작대` : ""}`;
  });
  result.textContent = `당첨: ${names.join(" / ")}`;
  fieldset.disabled = false;
  pointerCount.disabled = false;
  spin.disabled = false;
});

updateSelection();
