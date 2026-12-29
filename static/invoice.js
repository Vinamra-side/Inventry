const printInvoice = () => window.print();
document.querySelector('nav button').addEventListener('click', printInvoice);
window.addEventListener('load', printInvoice, {once: true});
