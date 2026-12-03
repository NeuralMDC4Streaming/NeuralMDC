for (const chapters of document.querySelectorAll('.chapters')) {
  const video = chapters.closest('article').querySelector('video');
  const buttons = [...chapters.querySelectorAll('button')];
  const updateChapter = () => {
    const current = buttons.filter(button => Number(button.dataset.seek) <= video.currentTime).pop();
    for (const button of buttons) {
      if (button === current) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
    }
  };
  for (const button of buttons) {
    button.addEventListener('click', () => {
      video.currentTime = Number(button.dataset.seek);
      video.play().catch(() => updateChapter());
    });
  }
  video.addEventListener('timeupdate', updateChapter);
  video.addEventListener('seeked', updateChapter);
  updateChapter();
  chapters.hidden = false;
}

const lab = document.querySelector('.cut-lab');
const slider = lab.querySelector('#cut-time');
function updateDecision() {
  const ms = Number(slider.value);
  // All calculations use integer kilobits in a one-second transfer window.
  const remaining = 3000 - 4 * ms;
  const spare = 8000 - 7000;
  const canMove = remaining <= spare;
  const delivered = (10000 - Math.max(0, remaining - spare)) / 1000;
  slider.setAttribute('aria-valuetext', ms + ' milliseconds');
  lab.querySelector('#cut-display').value = ms + ' ms';
  lab.querySelector('.cut-result').dataset.move = canMove ? 'yes' : 'no';
  lab.querySelector('#decision').textContent = canMove ? 'Move the rest of D5 to A' : 'Abort D5';
  const comparison = canMove ? '≤' : '>';
  lab.querySelector('#decision-math').textContent =
    (remaining / 1000).toFixed(2) + ' Mb left on B ' + comparison + ' 1.00 Mb spare on A.';
  lab.querySelector('#decision-outcome').textContent = canMove
    ? 'All five descriptions arrive by playback. H.265 can also finish the full chunk.'
    : 'Four descriptions can play. H.265 receives ' + delivered.toFixed(2) + ' of 10 Mb by the same deadline.';
}
slider.addEventListener('input', updateDecision);
updateDecision();
lab.hidden = false;
