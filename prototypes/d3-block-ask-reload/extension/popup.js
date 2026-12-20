const $ = (id) => document.getElementById(id);
const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
const { state, tab } = await chrome.runtime.sendMessage({ type: "status", tabId: active.id });
$("loggedIn").checked = state.loggedIn;
$("mode").value = state.mode;
$("domains").value = state.domains.join("\n");
$("status").textContent = tab
  ? `Automatic reloads: ${tab.reloads}\nReload needed: ${tab.needsReload}\nBlocked here: ${tab.denied.join(", ") || "none"}`
  : "No page information.";
$("apply").onclick = async () => {
  const domains = $("domains").value.split(/\s+/).filter(Boolean);
  await chrome.runtime.sendMessage({ type: "set", state: { loggedIn: $("loggedIn").checked, mode: $("mode").value, domains } });
  window.close();
};
$("reload").onclick = () => { chrome.tabs.reload(active.id); window.close(); };
