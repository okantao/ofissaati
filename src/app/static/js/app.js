// HTMX 4xx/5xx yanıtlarını varsayılan olarak ekrana basmaz. API'nin
// {"error": {"code", "message"}} gövdesindeki Türkçe mesaj, isteği atan formun
// .form-error alanına yazılır; form dışındaki isteklerde hedef alan kullanılır.
function errorTarget(event) {
  return event.detail.elt.querySelector(".form-error") || event.detail.target;
}

document.addEventListener("htmx:beforeRequest", (event) => {
  const box = event.detail.elt.querySelector(".form-error");
  if (box) box.textContent = "";
});

document.addEventListener("htmx:responseError", (event) => {
  const target = errorTarget(event);
  if (!target) return;
  let message = "Beklenmeyen bir hata oluştu.";
  try {
    const body = JSON.parse(event.detail.xhr.responseText);
    if (body && body.error && body.error.message) message = body.error.message;
  } catch (_) {
    // Gövde JSON değilse genel mesaj gösterilir.
  }
  target.textContent = message;
});

document.addEventListener("htmx:sendError", (event) => {
  const target = errorTarget(event);
  if (target) target.textContent = "Sunucuya ulaşılamadı. Bağlantınızı kontrol edin.";
});
