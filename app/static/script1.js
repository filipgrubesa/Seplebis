
// Action button (hold to join, tap for next)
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
            joinPost();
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
let joinedCurrent = false;

async function loadPosts() {
    const response = await fetch("/posts/unjoined?limit=100&offset=0", {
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
    if (joinedCurrent) {
        posts.splice(currentIndex, 1);
        if (currentIndex>=posts.length) {
            currentIndex = 0;
        }
    } else {
        currentIndex++;
        if (posts.length === 0) {
            document.getElementById("post").textContent = "No more posts.";
            document.getElementById("info").textContent = "";
            joinedCurrent = false;
            fitPostText();
            return;
        } else {
            if (currentIndex>=posts.length) {
                currentIndex = 0;
            }
        }
    }
    joinedCurrent = false;
    showPost();
}

async function joinPost() {
    if (posts.length === 0) {
            document.getElementById("post").textContent = "Can't join this.";
            document.getElementById("info").textContent = "";
            joinedCurrent = false;
            fitPostText();
            return;
    } else {
        const postId = posts[currentIndex].post_id;
        const response = await fetch(`/join/${postId}`, {
            method: "POST",
            credentials: "include"
        });
        if (response.status === 401) {
            window.location.href = "/static/index.html";
            return;
        }
        if (!response.ok) return;
        const data = await response.json();
        if (data.success) {
            posts[currentIndex].joined = data.joined;
            joinedCurrent = true;
            showPost();
        }
    }
}

function fitPostText() {
    const post = document.getElementById('post');
    if (!post) return;

    const row = post.parentElement;
    const container = document.querySelector('.container');

    // Red se ne rasteže na visinu grid trake (align-items: center ga
    // centrira i skuplja prema sadržaju), pa row.clientHeight nije
    // pouzdan. Umjesto toga računamo stvarnu visinu 50%-tne trake
    // izravno iz visine containera.
    const rowHeight = container.clientHeight * 0.5;

    // Prije mjerenja resetiramo line-height na 'normal' kako bi svaka
    // veličina fonta koristila svoj prirodni razmak redaka.
    post.style.lineHeight = 'normal';

    // FAZA 1: binarna pretraga najveće veličine fonta pri kojoj sadržaj
    // retka (bold tekst + brojač), uz normalan line-height, još uvijek
    // stane u dostupnu visinu retka. Ovime se fiksira broj redaka teksta.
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

    // FAZA 2: budući da promjena veličine fonta može ostaviti neiskorišten
    // prostor (jer prijelom u retke skače diskretno), sada finim
    // podešavanjem line-heighta (koji NE mijenja prijelom redaka) točno
    // popunjavamo preostali prostor do ruba retka.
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