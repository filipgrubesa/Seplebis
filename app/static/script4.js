// Action button (hold to create, tap to reset)
function buttonAction() {
    let pressStartTime = null;
    const button = document.getElementById("action");

    const cancelPress = () => {
        pressStartTime = null;
        button.classList.remove("glow");
    };

    button.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        pressStartTime = Date.now();
        button.classList.add("glow");
    });

    button.addEventListener("pointerup", () => {
        if (pressStartTime === null) return;
        const pressDuration = Date.now() - pressStartTime;
        cancelPress();
        if (pressDuration >= 2000) {
            createPost();
        } else {
            window.location.href = "/static/add.html";
        }
    });

    button.addEventListener("pointercancel", cancelPress);
    button.addEventListener("pointerleave", cancelPress);
}

async function checkAuth() {
    const response = await fetch("/posts/your?limit=1&offset=0", {
        credentials: "include"
    });
    if (response.status === 401) {
        window.location.href = "/static/index.html";
    }
}

async function createPost() {
    const postText = document.getElementById("post-input").value.trim();
    const neededRaw = document.getElementById("needed-input").value;
    const neededCount = Number(neededRaw);
    const messageEl = document.getElementById("message");

    if (!postText || !neededRaw || !Number.isInteger(neededCount) || neededCount < 1) {
        messageEl.textContent = "Fill both with valid values.";
        messageEl.hidden = false;
        return;
    }

    const response = await fetch("/posts/create", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ post: postText, needed: neededCount })
    });

    if (response.status === 401) {
        window.location.href = "/static/index.html";
        return;
    }

    if (response.status === 429) {
        messageEl.textContent = "Too many posts created, try again later.";
        messageEl.hidden = false;
        return;
    }

    if (!response.ok) {
        messageEl.textContent = "Post must be 1-2000 characters and needed 1-1,000,000.";
        messageEl.hidden = false;
        return;
    }

    const data = await response.json();

    if (data.success) {
        window.location.href = "/static/you.html";
    } else {
        messageEl.textContent = "Could not create post.";
        messageEl.hidden = false;
    }
}

function fitInputText() {
    const textarea = document.getElementById("post-input");
    if (!textarea) return;

    const container = document.querySelector(".container");
    const maxHeight = container.clientHeight * 0.50;

    const computedStyle = getComputedStyle(textarea);

    const measurer = document.createElement("div");
    measurer.style.position = "absolute";
    measurer.style.visibility = "hidden";
    measurer.style.width = textarea.clientWidth + "px";
    measurer.style.whiteSpace = "pre-wrap";
    measurer.style.wordWrap = "break-word";
    measurer.style.boxSizing = computedStyle.boxSizing;
    measurer.style.paddingTop = computedStyle.paddingTop;
    measurer.style.paddingBottom = computedStyle.paddingBottom;
    measurer.style.paddingLeft = computedStyle.paddingLeft;
    measurer.style.paddingRight = computedStyle.paddingRight;
    measurer.style.borderWidth = computedStyle.borderWidth;
    measurer.style.borderStyle = "solid";
    measurer.style.fontFamily = computedStyle.fontFamily;
    measurer.style.fontWeight = computedStyle.fontWeight;
    document.body.appendChild(measurer);

    measurer.textContent = textarea.value || textarea.placeholder;

    let fMin = 6;
    let fMax = 200;
    let bestFont = fMin;

    for (let i = 0; i < 25; i++) {
        const mid = (fMin + fMax) / 2;
        measurer.style.fontSize = mid + "px";
        measurer.style.lineHeight = "normal";

        if (measurer.scrollHeight <= maxHeight) {
            bestFont = mid;
            fMin = mid;
        } else {
            fMax = mid;
        }
    }

    document.body.removeChild(measurer);

    textarea.style.fontSize = (bestFont * 0.88) + "px";
    textarea.style.lineHeight = "normal";
}

function initInputText() {
    const textarea = document.getElementById("post-input");
    if (!textarea) return;

    const placeholderText = textarea.placeholder;
    textarea.value = placeholderText;
    fitInputText();
    textarea.value = "";
}

window.addEventListener("load", checkAuth);
window.addEventListener("load", initInputText);
document.getElementById("post-input").addEventListener("input", fitInputText);
window.addEventListener("resize", fitInputText);

buttonAction();
