
// Action button (hold to create, tap for next)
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
            window.location.href = "/static/add.html";
        } else {
            nextPost();
        }
    });

    button.addEventListener("pointercancel", cancelPress);
    button.addEventListener("pointerleave", cancelPress);
}

//POST
let posts = [];
let currentIndex = 0;

async function loadPosts() {
    const response = await fetch("/posts/your?limit=100&offset=0", {
        credentials: "include"
    });

    if (response.status === 401) {
        window.location.href = "/static/index.html";
        return true;
    }

    posts = await response.json();
    currentIndex = 0;
    showPost();
}

function showPost() {
    if (posts.length === 0) {
        fitPostText();
        return;
    } else {
        document.getElementById("post").textContent = posts[currentIndex].post;
        document.getElementById("info").textContent = `${posts[currentIndex].joined}/${posts[currentIndex].needed}`;
        fitPostText();
    }
}

function nextPost() {
    currentIndex++;
    if (posts.length === 0){
        document.getElementById("post").textContent = "No your posts.";
    }
    if (currentIndex>=posts.length) {
        currentIndex = 0;
    }
    showPost();
}

function fitPostText() {
    const post = document.getElementById('post');
    if (!post) return;

    const row = post.parentElement;
    const container = document.querySelector('.container');

    const rowHeight = container.clientHeight * 0.5;
    post.style.lineHeight = 'normal';

    let fMin = 6;
    let fMax = 200;
    let bestFont = fMin;

    for (let i = 0; i < 25; i++) {
        const mid = (fMin + fMax) / 2;
        post.style.fontSize = mid + 'px';

        if (row.scrollHeight <= rowHeight) {
            bestFont = mid;
            fMin = mid;
        } else {
            fMax = mid;
        }
    }

    post.style.fontSize = bestFont + 'px';
    post.style.lineHeight = 'normal';

    let naturalLH = parseFloat(getComputedStyle(post).lineHeight);
    if (isNaN(naturalLH)) {
        naturalLH = bestFont * 1.2;
    }

    let lhMin = naturalLH;
    let lhMax = naturalLH * 4;
    let bestLH = naturalLH;

    for (let i = 0; i < 30; i++) {
        const mid = (lhMin + lhMax) / 2;
        post.style.lineHeight = mid + 'px';

        if (row.scrollHeight <= rowHeight) {
            bestLH = mid;
            lhMin = mid;
        } else {
            lhMax = mid;
        }
    }

    post.style.lineHeight = bestLH + 'px';
}


window.addEventListener('load', loadPosts);

window.addEventListener('resize', fitPostText);

buttonAction();

// LOGOUT
async function logout() {
    try {
        await fetch("/logout", {
            method: "POST",
            credentials: "include"
        });
    } finally {
        // Go to the login page even if the request failed; the cookie expires anyway.
        window.location.href = "/static/index.html";
    }
}

document.getElementById("logout").addEventListener("click", logout);