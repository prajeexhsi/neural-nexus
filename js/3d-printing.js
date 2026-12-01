const requestForm = document.getElementById('printRequestForm');
const designInput = document.getElementById('designFile');
const fileName = document.getElementById('designFileName');
const statusMessage = document.getElementById('printRequestStatus');
const submitButton = document.getElementById('printRequestSubmit');
const maxFileSize = 10 * 1024 * 1024;
const allowedExtensions = /\.(stl|obj|3mf|step|stp|zip)$/i;

designInput.addEventListener('change', () => {
  const file = designInput.files[0];
  fileName.textContent = file ? `${file.name} · ${(file.size / 1024 / 1024).toFixed(2)} MB` : 'Choose a 3D design file (10 MB max).';
});

function readAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('The design file could not be read. Please select it again.'));
    reader.readAsDataURL(file);
  });
}

requestForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  statusMessage.textContent = '';
  const file = designInput.files[0];
  if (!file || !allowedExtensions.test(file.name)) {
    statusMessage.textContent = 'Choose an STL, OBJ, 3MF, STEP, STP, or ZIP design file.';
    return;
  }
  if (file.size > maxFileSize) {
    statusMessage.textContent = 'The design file must be 10 MB or smaller.';
    return;
  }

  submitButton.disabled = true;
  submitButton.textContent = 'Sending request…';
  statusMessage.textContent = 'Uploading your design and sending the request…';
  try {
    const values = Object.fromEntries(new FormData(requestForm).entries());
    const attachment = { name: file.name, type: file.type || 'application/octet-stream', data: await readAsDataUrl(file) };
    const message = `3D print request\nMaterial: ${values.material}\nQuantity: ${values.quantity}\nApproximate size: ${values.dimensions || 'Not specified'}\nColor: ${values.color || 'Not specified'}\nPrint details: ${values.details}`;
    const response = await fetch('/api/leads', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: values.name, email: values.email, requestType: '3D Printing', timeline: 'Quote requested', message, attachment })
    });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result?.lead) throw new Error(result?.error || 'The request could not be sent. Please try again.');
    requestForm.reset();
    fileName.textContent = 'Choose a 3D design file (10 MB max).';
    statusMessage.textContent = 'Thanks! Your design and print details have been sent. We’ll contact you to discuss the quote.';
  } catch (error) {
    statusMessage.textContent = error.message || 'The request could not be sent. Please try again.';
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = 'Send Design & Request';
  }
});
