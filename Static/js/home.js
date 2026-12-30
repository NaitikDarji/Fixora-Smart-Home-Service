/* ================= NAVBAR SCROLL ================= */

window.addEventListener("scroll", function () {
  const navbar = document.querySelector(".navbar");

  if (window.scrollY > 50) {
    navbar.classList.add("shadow");
  } else {
    navbar.classList.remove("shadow");
  }
});

/* ================= PAGE LOAD ================= */

document.addEventListener("DOMContentLoaded", function () {
  console.log("Fixora Smart Home Service - Home Page Loaded");
});
