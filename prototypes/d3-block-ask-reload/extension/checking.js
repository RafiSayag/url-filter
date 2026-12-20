const url = location.hash.slice(1);
const text = { BLOCKED: "Blocked by policy", NOT_LOGGED_IN: "Please log in" };
if (/^https?:\/\//.test(url)) {
  const host = new URL(url).hostname;
  document.getElementById("detail").textContent = host;
  const verdict = await chrome.runtime.sendMessage({ type: "check", url });
  if (verdict === "ALLOWED") {
    location.replace(url);
  } else {
    document.title = document.getElementById("title").textContent = text[verdict] ?? "Error";
  }
}
