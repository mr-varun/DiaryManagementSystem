// ===== General page behaviour =====
document.addEventListener("DOMContentLoaded", function () {

    // 1. Close flash messages (and hide them after 5 seconds)
    document.querySelectorAll(".alert").forEach(function (alert) {
        alert.querySelector(".alert-close").onclick = function () { alert.remove(); };
        setTimeout(function () {
            alert.style.opacity = "0";
            setTimeout(function () { alert.remove(); }, 400);
        }, 5000);
    });

    // 2. Mobile menu: open / close the sidebar
    var menuBtn = document.getElementById("menuBtn");
    var sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
        menuBtn.onclick = function () { sidebar.classList.toggle("open"); };
    }

    // 3. Confirm box (modal) for every form with class "confirm"
    var modal = document.getElementById("confirmModal");
    var pendingForm = null;
    document.querySelectorAll("form.confirm").forEach(function (form) {
        form.addEventListener("submit", function (e) {
            if (form.dataset.ok === "1") return;   // already confirmed
            e.preventDefault();
            pendingForm = form;
            document.getElementById("confirmText").textContent = form.dataset.msg || "Are you sure?";
            modal.classList.add("show");
        });
    });
    document.getElementById("confirmNo").onclick = function () {
        modal.classList.remove("show");
        pendingForm = null;
    };
    document.getElementById("confirmYes").onclick = function () {
        if (pendingForm) {
            pendingForm.dataset.ok = "1";
            pendingForm.requestSubmit();
        }
    };
    modal.onclick = function (e) { if (e.target === modal) modal.classList.remove("show"); };

    // 4. Show / hide password
    document.querySelectorAll(".show-pass").forEach(function (btn) {
        btn.onclick = function () {
            var input = btn.parentElement.querySelector("input");
            input.type = input.type === "password" ? "text" : "password";
        };
    });

    // 5. Character counter on the diary text box
    var content = document.getElementById("content");
    var counter = document.getElementById("charCount");
    if (content && counter) {
        var update = function () { counter.textContent = content.value.length + " characters"; };
        content.addEventListener("input", update);
        update();
    }

    // 6. Show a preview of the chosen photo before saving
    document.querySelectorAll(".image-input").forEach(function (input) {
        input.addEventListener("change", function () {
            var preview = input.form.querySelector(".image-preview");
            var file = input.files[0];
            if (!preview || !file) return;
            if (file.size > 5 * 1024 * 1024) {
                alert("Photo is too big. Maximum size is 5 MB.");
                input.value = "";
                return;
            }
            preview.src = URL.createObjectURL(file);
            preview.classList.remove("hidden");
        });
    });

    // 7. Admin: edit a category in the same form
    var catForm = document.getElementById("categoryForm");
    if (catForm) {
        var catId = document.getElementById("catId");
        var catName = document.getElementById("catName");
        var catBtn = document.getElementById("catBtn");
        var catCancel = document.getElementById("catCancel");
        document.querySelectorAll(".edit-cat").forEach(function (btn) {
            btn.onclick = function () {
                catId.value = btn.dataset.id;
                catName.value = btn.dataset.name;
                catBtn.textContent = "Update Category";
                catCancel.classList.remove("hidden");
                catName.focus();
            };
        });
        catCancel.onclick = function () {
            catId.value = "";
            catName.value = "";
            catBtn.textContent = "Add Category";
            catCancel.classList.add("hidden");
        };
    }
});
