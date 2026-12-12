// HTMX 4xx/5xx yanıtlarını varsayılan olarak ekrana basmaz. API'nin
// {"error": {"code", "message"}} gövdesindeki Türkçe mesajı hedef alana yazar.
document.addEventListener("htmx:responseError", (event) => {
  const target = event.detail.target;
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
  if (event.detail.target) {
    event.detail.target.textContent = "Sunucuya ulaşılamadı. Bağlantınızı kontrol edin.";
  }
});
