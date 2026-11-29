
async function signup(){
    const response = await fetch("/signup", {
        method: "POST"
    });

    if (response.status === 429) {
        const responseElement = document.getElementById("signup");
        responseElement.textContent = "Too many accounts created, try again later.";
        responseElement.hidden = false;
        return;
    }

    const data = await response.json();

    const responseElement = document.getElementById("signup");
    const userUnderline = document.createElement("u");
    userUnderline.textContent = data.username;
    const passUnderline = document.createElement("u");
    passUnderline.textContent = data.password;
    responseElement.replaceChildren("Username ", userUnderline, " Password ", passUnderline);
    responseElement.hidden = false;
    document.getElementById("signupbutton").style.display = "none";
    document.getElementById("message").hidden = false;
}

async function login(){
    const username = document.getElementById("username").value;
    const password = document.getElementById("password").value;
    const incorrect = document.getElementById("incorrect");

    if (!username || !password) {
        incorrect.textContent = "INCORRECT USERNAME OR PASSWORD";
        incorrect.hidden = false;
        return;
    }

    const response = await fetch("/login", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password })
    });

    if (response.status === 429) {
        incorrect.textContent = "TOO MANY ATTEMPTS, TRY AGAIN LATER";
        incorrect.hidden = false;
        return;
    }

    const data = await response.json();

    if (data.success){
        window.location.href = "/static/posts.html";
    } else{
        incorrect.textContent = "INCORRECT USERNAME OR PASSWORD";
        incorrect.hidden = false;
    }

}

const signupButton = document.getElementById("signupbutton");
if (signupButton) {
    signupButton.addEventListener("click", signup);
}

const loginButton = document.getElementById("loginbutton");
if (loginButton) {
    loginButton.addEventListener("click", login);
}

for (const fieldId of ["username", "password"]) {
    const field = document.getElementById(fieldId);
    if (field) {
        field.addEventListener("keydown", (event) => {
            if (event.key === "Enter") {
                login();
            }
        });
    }
}