document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("registrationForm");
  if (!form) return;
  const error = document.getElementById("formError");
  form.addEventListener("submit", (event) => {
    error.textContent = "";
    const phone = form.elements.phone.value.trim();
    const password = form.elements.password.value;
    if (!form.checkValidity()) {
      event.preventDefault();
      error.textContent = "कृपया सर्व आवश्यक माहिती योग्य प्रकारे भरा.";
      form.reportValidity();
      return;
    }
    if (!/^[0-9]{10}$/.test(phone)) {
      event.preventDefault();
      error.textContent = "मोबाईल नंबर 10 अंकी असावा.";
      return;
    }
    if (password.length < 8) {
      event.preventDefault();
      error.textContent = "Password किमान 8 अक्षरांचा असावा.";
    }
  });
});
