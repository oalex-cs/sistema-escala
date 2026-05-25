const publicState = {
  campanha: null,
};

const publicForm = document.querySelector("[data-public-form]");
const publicDates = document.querySelector("[data-public-dates]");
const publicNotice = document.querySelector("[data-public-notice]");
const publicSummary = document.querySelector("[data-public-summary]");

function setPublicNotice(message, kind = "info") {
  publicNotice.textContent = message;
  publicNotice.dataset.kind = kind;
}

async function publicApiRequest(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const payload = await response.json();

  if (!response.ok || payload.ok === false) {
    const message = payload.error?.message || "Nao foi possivel concluir a acao.";
    throw new Error(message);
  }

  return payload.data;
}

function renderCampaign(campanha) {
  publicState.campanha = campanha;

  if (!campanha) {
    publicSummary.textContent = "Nenhuma campanha ativa no momento.";
    publicForm.hidden = true;
    return;
  }

  publicSummary.textContent = `Campanha ativa: ${campanha.nome}.`;
  publicDates.innerHTML = "";

  if (campanha.sabados_formatados.length === 0) {
    publicSummary.textContent = `Campanha ativa: ${campanha.nome}. Nenhum sabado com culto cadastrado.`;
    publicForm.hidden = true;
    return;
  }

  publicForm.hidden = false;

  for (const item of campanha.sabados_formatados) {
    const label = document.createElement("label");
    label.className = "date-option";
    label.innerHTML = `
      <input type="checkbox" name="datas" value="${escapeHtml(item.data)}">
      <span>${escapeHtml(item.label)}</span>
    `;
    publicDates.appendChild(label);
  }
}

async function loadPublicCampaign() {
  try {
    const data = await publicApiRequest("/api/public/campanha");
    renderCampaign(data.campanha);
  } catch (error) {
    publicSummary.textContent = error.message;
    publicForm.hidden = true;
  }
}

publicForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(publicForm);
  const payload = {
    nome: formData.get("nome"),
    whatsapp: formData.get("whatsapp"),
    datas: formData.getAll("datas"),
  };

  try {
    await publicApiRequest("/api/public/disponibilidade", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    publicForm.reset();
    setPublicNotice("Disponibilidade enviada.");
  } catch (error) {
    setPublicNotice(error.message, "error");
  }
});

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

loadPublicCampaign();
