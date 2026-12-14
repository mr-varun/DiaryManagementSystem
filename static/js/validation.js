// ===== Simple form checks before sending to the server =====
document.addEventListener("DOMContentLoaded", function () {

    function showError(input, message) {
        input.classList.add("error");
        var old = input.parentElement.querySelector(".error-text");
        if (!old) {
            old = document.createElement("div");
            old.className = "error-text";
            input.insertAdjacentElement("afterend", old);
        }
        old.textContent = message;
    }

    function clearErrors(form) {
        form.querySelectorAll(".error").forEach(function (i) { i.classList.remove("error"); });
        form.querySelectorAll(".error-text").forEach(function (e) { e.remove(); });
    }

    var emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    document.querySelectorAll("form.validate").forEach(function (form) {
        form.setAttribute("novalidate", "novalidate");   // use our own messages

        form.addEventListener("submit", function (e) {
            clearErrors(form);
            var ok = true;

            // Required fields must not be empty
            form.querySelectorAll("[required]").forEach(function (input) {
                if (!input.value.trim()) {
                    showError(input, "This field is required.");
                    ok = false;
                }
            });

            // Email format
            form.querySelectorAll("input[type=email]").forEach(function (input) {
                if (input.value && !emailPattern.test(input.value.trim())) {
                    showError(input, "Enter a valid email address.");
                    ok = false;
                }
            });

            // Minimum length (passwords)
            form.querySelectorAll("[minlength]").forEach(function (input) {
                var min = parseInt(input.getAttribute("minlength"), 10);
                if (input.value && input.value.length < min) {
                    showError(input, "Must be at least " + min + " characters.");
                    ok = false;
                }
            });

            // Password and confirm password must match
            var pass = form.querySelector("#password");
            var confirm = form.querySelector("#confirm_password");
            if (pass && confirm && confirm.value && pass.value !== confirm.value) {
                showError(confirm, "Passwords do not match.");
                ok = false;
            }

            // Diary text should be at least 10 characters
            var content = form.querySelector("#content");
            if (content && content.value.trim() && content.value.trim().length < 10) {
                showError(content, "Write at least 10 characters.");
                ok = false;
            }

            if (!ok) {
                e.preventDefault();
                e.stopImmediatePropagation();   // do not open the confirm box
            }
        });
    });
});
