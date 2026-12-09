/*
 * Sürükle-bırak dosya yükleme alanı.
 *
 * Sayfadaki her <input type="file" data-dropzone> alanını, üzerine dosya bırakılabilen
 * bir kutuya dönüştürür. Bırakılan dosya aynı <input>'a aktarılır; form her zamanki
 * gibi gönderilir. Asıl doğrulama (uzantı, boyut, içerik imzası) yine sunucuda yapılır;
 * buradaki kontroller kullanıcıya erken uyarı vermek içindir.
 * JavaScript kapalıysa standart dosya seçme alanı çalışmaya devam eder.
 */
(function () {
  "use strict";

  function formatSize(bytes) {
    if (bytes < 1024) return bytes + " bayt";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1).replace(".", ",") + " KB";
    return (bytes / (1024 * 1024)).toFixed(1).replace(".", ",") + " MB";
  }

  function titleFromFileName(name) {
    var base = name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
    return base.charAt(0).toLocaleUpperCase("tr-TR") + base.slice(1);
  }

  function setup(input) {
    var allowed = (input.dataset.allowed || "").split(",").filter(Boolean);
    var maxBytes = parseFloat(input.dataset.maxMb || "0") * 1024 * 1024;
    var titleInput = input.dataset.titleTarget ? document.getElementById(input.dataset.titleTarget) : null;

    var zone = document.createElement("div");
    zone.className = "dropzone";
    zone.tabIndex = 0;
    zone.setAttribute("role", "button");
    zone.setAttribute("aria-label", "Dosya seçin veya buraya sürükleyin");
    zone.innerHTML =
      '<i class="bi bi-cloud-arrow-up dropzone-icon"></i>' +
      '<div class="dropzone-text"><strong>Dosyayı buraya sürükleyip bırakın</strong>' +
      '<span class="text-muted"> veya tıklayıp seçin</span></div>' +
      '<div class="dropzone-file small"></div>';
    input.parentNode.insertBefore(zone, input);
    input.classList.add("visually-hidden");
    var fileInfo = zone.querySelector(".dropzone-file");

    // Gizlenen zorunlu alan için tarayıcının kendi uyarısı görünmez; uyarıyı kutuda gösteririz.
    var required = input.required;
    input.required = false;
    if (input.form) {
      input.form.addEventListener("submit", function (e) {
        if (required && !(input.files && input.files.length)) {
          e.preventDefault();
          zone.classList.add("is-invalid");
          fileInfo.textContent = "Lütfen bir dosya seçin.";
          zone.focus();
        }
      });
    }

    function showFile() {
      zone.classList.remove("is-invalid", "has-file");
      fileInfo.textContent = "";
      var file = input.files && input.files[0];
      if (!file) return;
      var ext = (file.name.split(".").pop() || "").toLowerCase();
      var problem = "";
      if (allowed.length && allowed.indexOf(ext) === -1) {
        problem = "Bu dosya türüne izin verilmiyor (." + ext + ").";
      } else if (maxBytes && file.size > maxBytes) {
        problem = "Dosya çok büyük (" + formatSize(file.size) + ").";
      } else if (file.size === 0) {
        problem = "Dosya boş.";
      }
      zone.classList.add(problem ? "is-invalid" : "has-file");
      fileInfo.innerHTML = "";
      var icon = document.createElement("i");
      icon.className = "bi " + (problem ? "bi-exclamation-triangle text-danger" : "bi-file-earmark-check text-success");
      var text = document.createElement("span");
      text.textContent = " " + file.name + " – " + formatSize(file.size) + (problem ? " · " + problem : "");
      fileInfo.appendChild(icon);
      fileInfo.appendChild(text);
      if (!problem && titleInput && !titleInput.value.trim()) {
        titleInput.value = titleFromFileName(file.name);
      }
    }

    zone.addEventListener("click", function () { input.click(); });
    zone.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); }
    });
    input.addEventListener("change", showFile);

    ["dragenter", "dragover"].forEach(function (type) {
      zone.addEventListener(type, function (e) {
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
        zone.classList.add("is-dragover");
      });
    });
    ["dragleave", "dragend"].forEach(function (type) {
      zone.addEventListener(type, function () { zone.classList.remove("is-dragover"); });
    });
    zone.addEventListener("drop", function (e) {
      e.preventDefault();
      zone.classList.remove("is-dragover");
      var files = e.dataTransfer.files;
      if (!files || !files.length) return;
      if (files.length > 1) {
        fileInfo.textContent = "Her belge için tek dosya yüklenir; yalnızca ilk dosya alındı.";
      }
      var transfer = new DataTransfer();
      transfer.items.add(files[0]);
      input.files = transfer.files;
      showFile();
    });
  }

  // Alanın dışına bırakılan dosyayı tarayıcının açmasını (sayfadan çıkılmasını) engelle.
  window.addEventListener("dragover", function (e) { e.preventDefault(); });
  window.addEventListener("drop", function (e) { e.preventDefault(); });

  document.querySelectorAll('input[type="file"][data-dropzone]').forEach(setup);
})();
