const state = {
  membros: [],
  campanhas: [],
  selectedCampaignId: null,
  currentCampaign: null,
  currentScale: null,
};

const memberForm = document.querySelector("[data-member-form]");
const memberTableBody = document.querySelector("[data-members-body]");
const memberEmptyState = document.querySelector("[data-member-empty]");
const memberNotice = document.querySelector("[data-member-notice]");
const memberCount = document.querySelector("[data-members-count]");

const campaignForm = document.querySelector("[data-campaign-form]");
const campaignTableBody = document.querySelector("[data-campaigns-body]");
const campaignEmptyState = document.querySelector("[data-campaign-empty]");
const campaignNotice = document.querySelector("[data-campaign-notice]");
const campaignCount = document.querySelector("[data-campaigns-count]");
const saturdayEditor = document.querySelector("[data-saturday-editor]");
const saturdayCampaign = document.querySelector("[data-saturday-campaign]");
const saturdayNotice = document.querySelector("[data-saturday-notice]");
const saturdayOptions = document.querySelector("[data-saturday-options]");

const availabilityCampaign = document.querySelector("[data-availability-campaign]");
const availabilityNotice = document.querySelector("[data-availability-notice]");
const availabilityMembersCount = document.querySelector("[data-availability-members-count]");
const availabilityDatesCount = document.querySelector("[data-availability-dates-count]");
const availabilityByDate = document.querySelector("[data-availability-by-date]");
const availabilityByMember = document.querySelector("[data-availability-by-member]");
const clearAvailabilitiesButton = document.querySelector("[data-clear-availabilities]");

const scaleCampaign = document.querySelector("[data-scale-campaign]");
const scaleNotice = document.querySelector("[data-scale-notice]");
const scaleMembersCount = document.querySelector("[data-scale-members-count]");
const scaleAssignmentsCount = document.querySelector("[data-scale-assignments-count]");
const scaleByDate = document.querySelector("[data-scale-by-date]");
const scaleAlerts = document.querySelector("[data-scale-alerts]");
const generateScaleButton = document.querySelector("[data-generate-scale]");
const exportScaleButton = document.querySelector("[data-export-scale]");
const exportScaleImageButton = document.querySelector("[data-export-scale-image]");
const scaleEditor = document.querySelector("[data-scale-editor]");
const scaleEditorList = document.querySelector("[data-scale-editor-list]");
const csrfToken = document.querySelector("meta[name='csrf-token']")?.content || "";

function setNotice(element, message, kind = "info") {
  element.textContent = message;
  element.dataset.kind = kind;
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(csrfToken ? { "X-CSRF-Token": csrfToken } : {}),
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

function renderMembers() {
  memberTableBody.innerHTML = "";
  memberCount.textContent = String(state.membros.length);
  memberEmptyState.hidden = state.membros.length > 0;

  for (const membro of state.membros) {
    const row = document.createElement("tr");
    row.dataset.memberId = membro.id;
    row.innerHTML = `
      <td><strong>${escapeHtml(membro.nome)}</strong></td>
      <td>${escapeHtml(membro.whatsapp_formatado)}</td>
      <td>
        <span class="status ${membro.ativo ? "status-active" : "status-inactive"}">
          ${membro.ativo ? "Ativo" : "Inativo"}
        </span>
      </td>
      <td>
        <div class="actions">
          <button class="button button-secondary button-small" data-toggle-member>
            ${membro.ativo ? "Desativar" : "Ativar"}
          </button>
          <button class="button button-secondary button-small" data-delete-member>
            Remover
          </button>
        </div>
      </td>
    `;
    memberTableBody.appendChild(row);
  }
}

function renderCampaigns() {
  campaignTableBody.innerHTML = "";
  campaignCount.textContent = String(state.campanhas.length);
  campaignEmptyState.hidden = state.campanhas.length > 0;

  for (const campanha of state.campanhas) {
    const row = document.createElement("tr");
    row.dataset.campaignId = campanha.id;
    const sabados = campanha.sabados_formatados
      .map((item) => item.label)
      .join(", ");
    row.innerHTML = `
      <td><strong>${escapeHtml(campanha.nome)}</strong></td>
      <td>${escapeHtml(sabados || "Sem sabados")}</td>
      <td>
        <span class="status ${campanha.ativa ? "status-active" : "status-inactive"}">
          ${campanha.ativa ? "Ativa" : "Inativa"}
        </span>
      </td>
      <td>
        <div class="actions">
          <button
            class="button button-secondary button-small"
            data-activate-campaign
            ${campanha.ativa ? "disabled" : ""}
          >
            Ativar
          </button>
          <button class="button button-secondary button-small" data-select-campaign>
            Ver respostas
          </button>
        </div>
      </td>
    `;
    campaignTableBody.appendChild(row);
  }
}

async function loadMembers() {
  try {
    const data = await apiRequest("/api/membros");
    state.membros = data.membros;
    renderMembers();
    renderScaleEditor(state.currentCampaign, state.currentScale);
    setNotice(memberNotice, "Lista atualizada.");
  } catch (error) {
    setNotice(memberNotice, error.message, "error");
  }
}

async function loadCampaigns() {
  try {
    const data = await apiRequest("/api/campanhas");
    state.campanhas = data.campanhas;
    ensureSelectedCampaign();
    renderCampaigns();
    renderSaturdayEditor(getSelectedCampaign());
    setNotice(campaignNotice, "Lista atualizada.");
    await loadAvailabilities();
    await loadScale();
  } catch (error) {
    setNotice(campaignNotice, error.message, "error");
  }
}

function ensureSelectedCampaign() {
  if (state.campanhas.length === 0) {
    state.selectedCampaignId = null;
    return;
  }

  if (state.campanhas.some((campanha) => campanha.id === state.selectedCampaignId)) {
    return;
  }

  const activeCampaign = state.campanhas.find((campanha) => campanha.ativa);
  state.selectedCampaignId = (activeCampaign || state.campanhas[0]).id;
}

function getSelectedCampaign() {
  return state.campanhas.find((campanha) => campanha.id === state.selectedCampaignId) || null;
}

async function loadAvailabilities() {
  if (!state.selectedCampaignId) {
    renderAvailabilityEmpty("Selecione uma campanha para ver as respostas.");
    return;
  }

  try {
    const data = await apiRequest(
      `/api/campanhas/${state.selectedCampaignId}/disponibilidades`
    );
    renderAvailabilities(data.campanha, data.disponibilidades);
    setNotice(availabilityNotice, "Respostas atualizadas.");
  } catch (error) {
    renderAvailabilityEmpty(error.message);
    setNotice(availabilityNotice, error.message, "error");
  }
}

async function loadScale() {
  if (!state.selectedCampaignId) {
    renderScaleEmpty("Selecione uma campanha para ver ou gerar a escala.");
    return;
  }

  try {
    const data = await apiRequest(`/api/campanhas/${state.selectedCampaignId}/escala`);
    renderScale(data.campanha, data.escala);
    setNotice(scaleNotice, data.escala ? "Escala carregada." : "Nenhuma escala salva.");
  } catch (error) {
    renderScaleEmpty(error.message);
    setNotice(scaleNotice, error.message, "error");
  }
}

function renderAvailabilityEmpty(message) {
  availabilityCampaign.textContent = message;
  availabilityMembersCount.textContent = "0";
  availabilityDatesCount.textContent = "0";
  availabilityByDate.innerHTML = "";
  availabilityByMember.innerHTML = "";
  clearAvailabilitiesButton.disabled = true;
}

function renderScaleEmpty(message) {
  state.currentCampaign = null;
  state.currentScale = null;
  scaleCampaign.textContent = message;
  scaleMembersCount.textContent = "0";
  scaleAssignmentsCount.textContent = "0";
  scaleByDate.innerHTML = "";
  scaleAlerts.innerHTML = "";
  generateScaleButton.disabled = !state.selectedCampaignId;
  exportScaleButton.disabled = true;
  exportScaleImageButton.disabled = true;
  renderScaleEditor(null, null);
}

function renderAvailabilities(campanha, disponibilidades) {
  availabilityCampaign.textContent = `Campanha selecionada: ${campanha.nome}.`;
  availabilityMembersCount.textContent = String(disponibilidades.total_respostas);
  availabilityDatesCount.textContent = String(disponibilidades.total_disponibilidades);
  clearAvailabilitiesButton.disabled = false;

  availabilityByDate.innerHTML = "";
  for (const item of disponibilidades.por_data) {
    const block = document.createElement("article");
    block.className = "availability-item";
    const members = item.membros.length
      ? item.membros
          .map((member) => `<li>${escapeHtml(member.nome)}</li>`)
          .join("")
      : "<li>Nenhum membro disponivel.</li>";
    block.innerHTML = `
      <div class="availability-item-heading">
        <strong>${escapeHtml(item.label)}</strong>
        <span>${item.total}</span>
      </div>
      <ul>${members}</ul>
    `;
    availabilityByDate.appendChild(block);
  }

  availabilityByMember.innerHTML = "";
  if (disponibilidades.por_membro.length === 0) {
    availabilityByMember.innerHTML = `
      <article class="availability-item">
        <p>Nenhum membro respondeu esta campanha.</p>
      </article>
    `;
    return;
  }

  for (const item of disponibilidades.por_membro) {
    const block = document.createElement("article");
    block.className = "availability-item";
    const dates = item.datas
      .map((availabilityDate) => `<li>${escapeHtml(availabilityDate.label)}</li>`)
      .join("");
    block.innerHTML = `
      <div class="availability-item-heading">
        <strong>${escapeHtml(item.membro.nome)}</strong>
        <span>${item.total}</span>
      </div>
      <p>${escapeHtml(item.membro.whatsapp_formatado || "")}</p>
      <ul>${dates}</ul>
    `;
    availabilityByMember.appendChild(block);
  }
}

function renderSaturdayEditor(campanha) {
  if (!campanha) {
    saturdayEditor.hidden = true;
    saturdayCampaign.textContent = "Selecione uma campanha para ajustar as datas.";
    saturdayOptions.innerHTML = "";
    return;
  }

  const activeDates = new Set(campanha.sabados || []);
  const allSaturdays = campanha.todos_sabados_formatados || campanha.sabados_formatados || [];

  saturdayEditor.hidden = false;
  saturdayCampaign.textContent = `Campanha selecionada: ${campanha.nome}.`;
  saturdayOptions.innerHTML = "";

  for (const saturday of allSaturdays) {
    const label = document.createElement("label");
    label.className = "date-option";
    label.innerHTML = `
      <input
        type="checkbox"
        name="sabados"
        value="${escapeHtml(saturday.data)}"
        ${activeDates.has(saturday.data) ? "checked" : ""}
      >
      <span>${escapeHtml(saturday.label)}</span>
    `;
    saturdayOptions.appendChild(label);
  }
}

function renderScale(campanha, escala) {
  state.currentCampaign = campanha;
  state.currentScale = escala;
  scaleCampaign.textContent = `Campanha selecionada: ${campanha.nome}.`;
  generateScaleButton.disabled = false;
  exportScaleButton.disabled = !escala;
  exportScaleImageButton.disabled = !escala;

  if (!escala) {
    scaleMembersCount.textContent = "0";
    scaleAssignmentsCount.textContent = "0";
    scaleByDate.innerHTML = `
      <article class="availability-item">
        <p>Nenhuma escala gerada para esta campanha.</p>
      </article>
    `;
    scaleAlerts.innerHTML = "";
    renderScaleEditor(campanha, null);
    return;
  }

  scaleMembersCount.textContent = String(escala.estatisticas.membros_escalados);
  scaleAssignmentsCount.textContent = String(escala.estatisticas.total_escalados);

  scaleByDate.innerHTML = "";
  for (const item of escala.itens) {
    const block = document.createElement("article");
    block.className = "availability-item";
    const members = item.membros.length
      ? item.membros
          .map((member) => `<li>${escapeHtml(member.nome)}</li>`)
          .join("")
      : "<li>Ninguem escalado.</li>";
    block.innerHTML = `
      <div class="availability-item-heading">
        <strong>${escapeHtml(item.label)}</strong>
        <span>${item.total}/${item.vagas}</span>
      </div>
      <ul>${members}</ul>
    `;
    scaleByDate.appendChild(block);
  }

  scaleAlerts.innerHTML = "";
  if (escala.alertas.length === 0) {
    scaleAlerts.innerHTML = `
      <article class="availability-item">
        <p>Nenhum alerta para esta escala.</p>
      </article>
    `;
    renderScaleEditor(campanha, escala);
    return;
  }

  for (const alert of escala.alertas) {
    const block = document.createElement("article");
    block.className = "availability-item";
    block.innerHTML = `
      <div class="availability-item-heading">
        <strong>${escapeHtml(alert.label)}</strong>
      </div>
      <p>${escapeHtml(alert.mensagem)}</p>
    `;
    scaleAlerts.appendChild(block);
  }
  renderScaleEditor(campanha, escala);
}

function renderScaleEditor(campanha, escala) {
  if (!campanha) {
    scaleEditor.hidden = true;
    scaleEditorList.innerHTML = "";
    return;
  }

  scaleEditor.hidden = false;
  scaleEditorList.innerHTML = "";

  const activeMembers = state.membros.filter((member) => member.ativo);
  const itemsByDate = new Map((escala?.itens || []).map((item) => [item.data, item]));

  for (const saturday of campanha.sabados_formatados) {
    const item = itemsByDate.get(saturday.data);
    const selectedIds = (item?.membros || []).map((member) => member.id);
    const row = document.createElement("article");
    row.className = "scale-editor-row";
    row.dataset.scaleDate = saturday.data;
    row.innerHTML = `
      <strong>${escapeHtml(saturday.label)}</strong>
      <div class="scale-editor-controls">
        ${renderMemberSelect(activeMembers, selectedIds[0] || "")}
        ${renderMemberSelect(activeMembers, selectedIds[1] || "")}
      </div>
    `;
    scaleEditorList.appendChild(row);
  }
}

function renderMemberSelect(members, selectedId) {
  const options = [
    `<option value="">Sem membro</option>`,
    ...members.map((member) => {
      const selected = member.id === selectedId ? " selected" : "";
      return `<option value="${escapeHtml(member.id)}"${selected}>${escapeHtml(member.nome)}</option>`;
    }),
  ];

  return `<select name="membro_id">${options.join("")}</select>`;
}

memberForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(memberForm);
  const payload = {
    nome: formData.get("nome"),
    whatsapp: formData.get("whatsapp"),
  };

  try {
    await apiRequest("/api/membros", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    memberForm.reset();
    await loadMembers();
    setNotice(memberNotice, "Membro cadastrado.");
  } catch (error) {
    setNotice(memberNotice, error.message, "error");
  }
});

campaignForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(campaignForm);
  const payload = {
    mes: formData.get("mes"),
    ativa: formData.get("ativa") === "on",
  };

  try {
    await apiRequest("/api/campanhas", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    campaignForm.reset();
    campaignForm.querySelector("[name='ativa']").checked = true;
    await loadCampaigns();
    setNotice(campaignNotice, "Campanha criada.");
  } catch (error) {
    setNotice(campaignNotice, error.message, "error");
  }
});

memberTableBody.addEventListener("click", async (event) => {
  const row = event.target.closest("tr");
  if (!row) return;

  const member = state.membros.find((item) => item.id === row.dataset.memberId);
  if (!member) return;

  try {
    if (event.target.matches("[data-toggle-member]")) {
      await apiRequest(`/api/membros/${member.id}`, {
        method: "PUT",
        body: JSON.stringify({ ativo: !member.ativo }),
      });
      await loadMembers();
      setNotice(memberNotice, member.ativo ? "Membro desativado." : "Membro ativado.");
    }

    if (event.target.matches("[data-delete-member]")) {
      await apiRequest(`/api/membros/${member.id}`, {
        method: "DELETE",
      });
      await loadMembers();
      setNotice(memberNotice, "Membro removido.");
    }
  } catch (error) {
    setNotice(memberNotice, error.message, "error");
  }
});

campaignTableBody.addEventListener("click", async (event) => {
  const row = event.target.closest("tr");
  if (!row) return;

  const campaign = state.campanhas.find((item) => item.id === row.dataset.campaignId);
  if (!campaign) return;

  try {
    if (event.target.matches("[data-activate-campaign]")) {
      await apiRequest(`/api/campanhas/${campaign.id}/ativar`, { method: "POST" });
      state.selectedCampaignId = campaign.id;
      await loadCampaigns();
      setNotice(campaignNotice, "Campanha ativada.");
    }

    if (event.target.matches("[data-select-campaign]")) {
      state.selectedCampaignId = campaign.id;
      renderSaturdayEditor(campaign);
      await loadAvailabilities();
      await loadScale();
      setNotice(availabilityNotice, "Campanha selecionada.");
    }
  } catch (error) {
    setNotice(campaignNotice, error.message, "error");
  }
});

saturdayEditor.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.selectedCampaignId) return;

  const sabados = [...saturdayOptions.querySelectorAll("input[name='sabados']:checked")]
    .map((input) => input.value);

  try {
    const data = await apiRequest(
      `/api/campanhas/${state.selectedCampaignId}/sabados`,
      {
        method: "PUT",
        body: JSON.stringify({ sabados }),
      }
    );

    state.campanhas = state.campanhas.map((campanha) => (
      campanha.id === data.campanha.id ? data.campanha : campanha
    ));
    state.currentCampaign = data.campanha;
    state.currentScale = data.escala;
    renderCampaigns();
    renderSaturdayEditor(data.campanha);
    await loadAvailabilities();
    renderScale(data.campanha, data.escala);
    setNotice(campaignNotice, "Sabados da campanha atualizados.");
    setNotice(saturdayNotice, "Sabados salvos.");
    setNotice(
      scaleNotice,
      data.escala ? "Escala ajustada aos sabados selecionados." : "Nenhuma escala salva."
    );
  } catch (error) {
    setNotice(saturdayNotice, error.message, "error");
  }
});

clearAvailabilitiesButton.addEventListener("click", async () => {
  if (!state.selectedCampaignId) return;

  try {
    const data = await apiRequest(
      `/api/campanhas/${state.selectedCampaignId}/zerar-respostas`,
      { method: "POST" }
    );
    await loadAvailabilities();
    await loadScale();
    setNotice(availabilityNotice, `${data.removidas} respostas removidas.`);
  } catch (error) {
    setNotice(availabilityNotice, error.message, "error");
  }
});

generateScaleButton.addEventListener("click", async () => {
  if (!state.selectedCampaignId) return;

  try {
    const data = await apiRequest(
      `/api/campanhas/${state.selectedCampaignId}/gerar-escala`,
      { method: "POST" }
    );
    renderScale(data.campanha, data.escala);
    setNotice(scaleNotice, "Escala gerada e salva.");
  } catch (error) {
    setNotice(scaleNotice, error.message, "error");
  }
});

exportScaleButton.addEventListener("click", () => {
  if (!state.selectedCampaignId || !state.currentScale) return;

  window.location.href = `/api/campanhas/${encodeURIComponent(
    state.selectedCampaignId
  )}/exportar-csv`;
});

exportScaleImageButton.addEventListener("click", async () => {
  if (!state.currentCampaign || !state.currentScale) return;

  try {
    await exportScaleAsJpeg(state.currentCampaign, state.currentScale);
    setNotice(scaleNotice, "Imagem JPEG gerada.");
  } catch (error) {
    setNotice(scaleNotice, error.message, "error");
  }
});

scaleEditor.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.selectedCampaignId) return;

  const itens = [...scaleEditorList.querySelectorAll("[data-scale-date]")].map((row) => ({
    data: row.dataset.scaleDate,
    membro_ids: [...row.querySelectorAll("select")]
      .map((select) => select.value)
      .filter(Boolean),
  }));

  try {
    const data = await apiRequest(`/api/campanhas/${state.selectedCampaignId}/escala`, {
      method: "PUT",
      body: JSON.stringify({ itens }),
    });
    renderScale(data.campanha, data.escala);
    setNotice(scaleNotice, "Escala salva.");
  } catch (error) {
    setNotice(scaleNotice, error.message, "error");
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

function exportScaleAsJpeg(campanha, escala) {
  const canvas = buildScaleImageCanvas(campanha, escala);
  const filename = `escala-${safeFileName(campanha.id || "campanha")}.jpg`;

  if (canvas.toBlob) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => {
          if (!blob) {
            reject(new Error("Nao foi possivel gerar a imagem da escala."));
            return;
          }

          downloadBlob(blob, filename);
          resolve();
        },
        "image/jpeg",
        0.92
      );
    });
  }

  const link = document.createElement("a");
  link.href = canvas.toDataURL("image/jpeg", 0.92);
  link.download = filename;
  link.click();
  return Promise.resolve();
}

function buildScaleImageCanvas(campanha, escala) {
  const width = 1600;
  const margin = 96;
  const headerHeight = 240;
  const rowHeight = 170;
  const footerHeight = 96;
  const items = escala.itens || [];
  const height = headerHeight + items.length * rowHeight + footerHeight;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;

  const context = canvas.getContext("2d");
  if (!context) {
    throw new Error("Seu navegador nao conseguiu preparar a imagem.");
  }

  const colors = {
    surface: "#FFFFFF",
    surfaceMuted: "#F9FBFF",
    text: "#1F1F1F",
    muted: "#758696",
    line: "#D9E2FF",
    lineStrong: "#C5CCE3",
    accent: "#225AEA",
    accentDark: "#072F94",
  };

  context.fillStyle = colors.surface;
  context.fillRect(0, 0, width, height);
  drawImageGrid(context, width, height, 96, colors.line);

  context.fillStyle = colors.accent;
  roundRect(context, margin, 72, 78, 12, 6);
  context.fill();
  context.fillStyle = colors.text;
  context.font = "700 72px Inter, Arial, sans-serif";
  context.textBaseline = "top";
  context.fillText("Escala", margin, 100);
  context.font = "700 44px Inter, Arial, sans-serif";
  context.fillText(campanha.nome, margin, 178);
  context.font = "700 28px Inter, Arial, sans-serif";
  context.fillStyle = colors.muted;
  context.fillText(`${escala.estatisticas.total_escalados} alocacoes`, width - 360, 112);
  context.fillText(`${escala.estatisticas.membros_escalados} pessoas`, width - 360, 154);

  let y = headerHeight;
  for (const item of items) {
    drawScaleImageRow(context, item, margin, y, width - margin * 2, rowHeight, colors);
    y += rowHeight;
  }

  context.fillStyle = colors.muted;
  context.font = "700 24px Inter, Arial, sans-serif";
  context.fillText("Gerado pelo Sistema de Escala", margin, height - 58);

  return canvas;
}

function drawImageGrid(context, width, height, size, color) {
  context.strokeStyle = color;
  context.lineWidth = 1;

  for (let x = 0; x <= width; x += size) {
    context.beginPath();
    context.moveTo(x, 0);
    context.lineTo(x, height);
    context.stroke();
  }

  for (let y = 0; y <= height; y += size) {
    context.beginPath();
    context.moveTo(0, y);
    context.lineTo(width, y);
    context.stroke();
  }
}

function drawScaleImageRow(context, item, x, y, width, height, colors) {
  const dateWidth = 300;
  const slotWidth = (width - dateWidth) / 2;
  const members = item.membros || [];
  const alerts = item.alertas || [];

  context.fillStyle = colors.surface;
  roundRect(context, x, y + 8, width, height - 16, 24);
  context.fill();
  context.strokeStyle = colors.lineStrong;
  context.lineWidth = 2;
  context.stroke();

  context.fillStyle = colors.surfaceMuted;
  roundRect(context, x + 10, y + 18, dateWidth - 20, height - 36, 18);
  context.fill();
  context.strokeStyle = colors.line;
  context.beginPath();
  context.moveTo(x + dateWidth, y);
  context.lineTo(x + dateWidth, y + height);
  context.stroke();

  context.fillStyle = colors.accent;
  context.font = "700 28px Inter, Arial, sans-serif";
  context.fillText(item.label, x + 28, y + 32);
  context.fillStyle = colors.muted;
  context.font = "700 22px Inter, Arial, sans-serif";
  context.fillText(`${item.total}/${item.vagas} vagas`, x + 28, y + 74);

  if (alerts.length) {
    context.font = "700 19px Inter, Arial, sans-serif";
    drawWrappedText(context, alerts.join(" | "), x + 28, y + 108, dateWidth - 56, 24, 2);
  }

  for (let index = 0; index < 2; index += 1) {
    const slotX = x + dateWidth + slotWidth * index;
    const member = members[index];

    if (index > 0) {
      context.strokeStyle = colors.line;
      context.beginPath();
      context.moveTo(slotX, y);
      context.lineTo(slotX, y + height);
      context.stroke();
    }

    context.fillStyle = colors.muted;
    context.font = "700 22px Inter, Arial, sans-serif";
    context.fillText(`Vaga ${index + 1}`, slotX + 32, y + 32);
    context.fillStyle = colors.text;
    context.font = "700 34px Inter, Arial, sans-serif";
    drawWrappedText(
      context,
      member?.nome || "Sem membro",
      slotX + 32,
      y + 70,
      slotWidth - 64,
      40,
      2
    );
    context.fillStyle = colors.muted;
    context.font = "700 23px Inter, Arial, sans-serif";
    context.fillText(member?.whatsapp_formatado || "", slotX + 32, y + 140);
  }
}

function roundRect(context, x, y, width, height, radius) {
  const safeRadius = Math.min(radius, width / 2, height / 2);
  context.beginPath();
  context.moveTo(x + safeRadius, y);
  context.lineTo(x + width - safeRadius, y);
  context.quadraticCurveTo(x + width, y, x + width, y + safeRadius);
  context.lineTo(x + width, y + height - safeRadius);
  context.quadraticCurveTo(x + width, y + height, x + width - safeRadius, y + height);
  context.lineTo(x + safeRadius, y + height);
  context.quadraticCurveTo(x, y + height, x, y + height - safeRadius);
  context.lineTo(x, y + safeRadius);
  context.quadraticCurveTo(x, y, x + safeRadius, y);
  context.closePath();
}

function drawWrappedText(context, text, x, y, maxWidth, lineHeight, maxLines) {
  const words = String(text || "").split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  let truncated = false;

  for (const word of words) {
    const fittedWord = fitTextToWidth(context, word, maxWidth);
    if (fittedWord !== word) {
      truncated = true;
    }
    const nextLine = line ? `${line} ${word}` : word;
    if (context.measureText(nextLine).width <= maxWidth) {
      line = nextLine;
      continue;
    }

    if (line) {
      lines.push(line);
      line = fittedWord;
    } else {
      lines.push(fittedWord);
    }

    if (lines.length === maxLines) {
      truncated = true;
      break;
    }
  }

  if (line && lines.length < maxLines) {
    lines.push(line);
  }

  if (lines.length === maxLines && words.join(" ").length > lines.join(" ").length) {
    truncated = true;
  }

  for (let index = 0; index < lines.length; index += 1) {
    const textLine = index === maxLines - 1 && truncated
      ? fitTextToWidth(context, `${lines[index]}...`, maxWidth)
      : lines[index];
    context.fillText(textLine, x, y + lineHeight * index);
  }
}

function fitTextToWidth(context, text, maxWidth) {
  if (context.measureText(text).width <= maxWidth) {
    return text;
  }

  let fitted = text;
  while (fitted.length > 1 && context.measureText(`${fitted}...`).width > maxWidth) {
    fitted = fitted.slice(0, -1);
  }

  return `${fitted}...`;
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function safeFileName(value) {
  return String(value || "escala")
    .toLowerCase()
    .replace(/[^a-z0-9-]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

async function initAdmin() {
  await loadMembers();
  await loadCampaigns();
}

initAdmin();
