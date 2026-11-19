(function () {
  "use strict";

  var form = document.getElementById("slug-form");
  if (!form) return;

  var input = document.getElementById("slug-input");
  var output = document.getElementById("slug-output");
  var lengthLabel = document.getElementById("slug-result-length");
  var hint = document.getElementById("slug-output-hint");
  var errorBox = document.getElementById("slug-error");
  var errorMessage = document.getElementById("slug-error-message");
  var copyBtn = document.getElementById("slug-copy-btn");
  var pasteBtn = document.getElementById("slug-paste-btn");
  var clearBtn = document.getElementById("slug-clear-btn");
  var wordCount = document.getElementById("slug-word-count");
  var charCount = document.getElementById("slug-char-count");
  var separator = document.getElementById("slug-separator");
  var maxLength = document.getElementById("slug-max-length");
  var allowUnicode = document.getElementById("slug-allow-unicode");
  var csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');

  var apiUrl = form.getAttribute("data-api-url");
  var csrfToken = csrfInput ? csrfInput.value : "";
  var debounceTimer = null;
  var requestId = 0;
  var copyResetTimer = null;

  function updateCounts() {
    var text = input.value;
    charCount.textContent = text.length.toLocaleString();
    var words = text.trim() ? text.trim().split(/\s+/).length : 0;
    wordCount.textContent = words.toLocaleString();
  }

  function showError(message) {
    errorMessage.textContent = message;
    errorBox.classList.remove("hidden");
    errorBox.classList.add("flex");
  }

  function hideError() {
    errorBox.classList.add("hidden");
    errorBox.classList.remove("flex");
    errorMessage.textContent = "";
  }

  function renderSlug(slug) {
    output.textContent = slug || "";
    lengthLabel.textContent = slug ? slug.length + " chars" : "Ready";
    hint.classList.toggle("hidden", Boolean(slug));
  }

  function payload() {
    return {
      text: input.value,
      separator: separator.value,
      max_length: maxLength.value ? Number(maxLength.value) : null,
      allow_unicode: allowUnicode.checked
    };
  }

  function requestSlug() {
    updateCounts();

    if (!input.value.trim()) {
      renderSlug("");
      hideError();
      return;
    }

    var currentRequest = ++requestId;

    fetch(apiUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken
      },
      body: JSON.stringify(payload())
    })
      .then(function (response) {
        return response.json().then(function (data) {
          return { ok: response.ok, data: data };
        });
      })
      .then(function (result) {
        if (currentRequest !== requestId) return;

        if (!result.ok || result.data.status !== "success") {
          renderSlug("");
          showError(result.data.message || "Could not generate a slug.");
          return;
        }

        hideError();
        renderSlug(result.data.slug);
      })
      .catch(function () {
        if (currentRequest !== requestId) return;
        renderSlug("");
        showError("Could not reach the slug service. Please try again.");
      });
  }

  function scheduleRequest() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(requestSlug, 250);
  }

  input.addEventListener("input", scheduleRequest);
  separator.addEventListener("change", requestSlug);
  maxLength.addEventListener("input", scheduleRequest);
  allowUnicode.addEventListener("change", requestSlug);

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    window.clearTimeout(debounceTimer);
    requestSlug();
  });

  copyBtn.addEventListener("click", function () {
    var slug = output.textContent.trim();
    if (!slug) return;

    function markCopied() {
      window.clearTimeout(copyResetTimer);
      copyBtn.textContent = "Copied";
      copyResetTimer = window.setTimeout(function () {
        copyBtn.textContent = "Copy";
      }, 1500);
    }

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(slug).then(markCopied).catch(function () {
        selectOutput();
      });
    } else {
      selectOutput();
    }
  });

  function selectOutput() {
    var range = document.createRange();
    range.selectNodeContents(output);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  pasteBtn.addEventListener("click", function () {
    if (navigator.clipboard && navigator.clipboard.readText) {
      navigator.clipboard.readText().then(function (text) {
        if (!text) return;
        input.value = text;
        updateCounts();
        requestSlug();
      }).catch(function () {
        input.focus();
      });
    } else {
      input.focus();
    }
  });

  clearBtn.addEventListener("click", function () {
    input.value = "";
    updateCounts();
    renderSlug("");
    hideError();
    input.focus();
  });

  updateCounts();
  if (input.value.trim()) {
    requestSlug();
  }
})();
