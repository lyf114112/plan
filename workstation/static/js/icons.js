window.refreshWorkstationIcons = function refreshWorkstationIcons() {
  if (typeof lucide !== 'undefined') {
    window.requestAnimationFrame(function () {
      lucide.createIcons();
    });
  }
};
