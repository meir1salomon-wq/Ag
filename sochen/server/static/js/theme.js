// נטען לפני הציור הראשון, כדי שהמסך לא יהבהב בין בהיר לכהה
(() => {
  const saved = localStorage.getItem("theme");
  if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
})();
