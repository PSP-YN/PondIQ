(() => {
  "use strict";

  const form = document.getElementById("pilot-interest-form");
  const message = document.getElementById("pilot-interest-message");
  const deletionPanel = document.getElementById("pilot-deletion-panel");
  const deletionId = document.getElementById("pilot-deletion-id");
  const deletionToken = document.getElementById("pilot-deletion-token");
  const deleteForm = document.getElementById("pilot-delete-form");
  const deleteMessage = document.getElementById("pilot-delete-message");
  if (!form || !message) return;

  const config = window.PONDIQ_CONFIG || {};
  const baseUrl = String(config.apiBaseUrl || "").trim().replace(/\/+$/, "");
  const endpoint = (path) => `${baseUrl}${path}`;
  const setMessage = (target, text, kind = "muted") => {
    target.textContent = text;
    target.dataset.state = kind;
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const button = form.querySelector('button[type="submit"]');
    const fields = new FormData(form);
    const phone = String(fields.get("phone") || "").trim();
    const email = String(fields.get("email") || "").trim();
    const preferred = String(fields.get("preferred_contact") || "");
    if (!phone && !email) {
      setMessage(message, "Enter a phone number or email address so we can reply.", "error");
      return;
    }
    if ((preferred === "PHONE" || preferred === "WHATSAPP") && !phone) {
      setMessage(message, "Enter a phone number or choose email as the preferred contact method.", "error");
      return;
    }
    if (preferred === "EMAIL" && !email) {
      setMessage(message, "Enter an email address or choose phone/WhatsApp as the preferred contact method.", "error");
      return;
    }

    const payload = {
      contact_name: String(fields.get("contact_name") || "").trim(),
      phone,
      email,
      preferred_contact: preferred,
      district: String(fields.get("district") || ""),
      farm_type: String(fields.get("farm_type") || ""),
      pond_count: Number(fields.get("pond_count")),
      biggest_challenge: String(fields.get("biggest_challenge") || ""),
      notes: String(fields.get("notes") || "").trim(),
      consent: fields.get("consent") === "yes",
      website: String(fields.get("website") || "").trim(),
    };

    button.disabled = true;
    button.textContent = "Submitting…";
    setMessage(message, "Submitting your consented enquiry securely…");
    deletionPanel.hidden = true;
    try {
      const response = await fetch(endpoint("/api/pilot-interest"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        cache: "no-store",
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || `Submission failed (${response.status})`);
      form.reset();
      setMessage(message, result.id
        ? "Enquiry received. An authorised team member can now review it. Save the deletion token below."
        : "Thank you. Your request has been received.", "success");
      if (result.id && result.deletion_token) {
        deletionId.textContent = `Enquiry ID: ${result.id}`;
        deletionToken.textContent = result.deletion_token;
        deletionPanel.hidden = false;
      }
    } catch (error) {
      setMessage(message, error.message || "We could not submit the enquiry. Please retry later.", "error");
    } finally {
      button.disabled = false;
      button.textContent = "Send pilot enquiry";
    }
  });

  if (deleteForm) {
    deleteForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!deleteForm.reportValidity()) return;
      const fields = new FormData(deleteForm);
      const id = String(fields.get("id") || "").trim();
      const token = String(fields.get("token") || "").trim();
      const button = deleteForm.querySelector('button[type="submit"]');
      button.disabled = true;
      setMessage(deleteMessage, "Checking deletion request…");
      try {
        const response = await fetch(endpoint(`/api/pilot-interest/${encodeURIComponent(id)}`), {
          method: "DELETE",
          headers: { "X-Deletion-Token": token },
          cache: "no-store",
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(result.error || `Deletion failed (${response.status})`);
        deleteForm.reset();
        setMessage(deleteMessage, "Your enquiry and contact details have been deleted.", "success");
      } catch (error) {
        setMessage(deleteMessage, error.message || "Deletion could not be verified.", "error");
      } finally {
        button.disabled = false;
      }
    });
  }
})();
