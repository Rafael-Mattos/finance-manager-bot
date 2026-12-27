const savedTheme = localStorage.getItem('summary-theme');
if (savedTheme) document.documentElement.dataset.theme = savedTheme;
