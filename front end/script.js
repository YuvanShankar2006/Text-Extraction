
const fileInput = document.getElementById("fileInput");
const dropArea = document.getElementById("dropArea");
const filePreview = document.getElementById("filePreview");

const fileName = document.getElementById("fileName");
const fileSize = document.getElementById("fileSize");
const fileIcon = document.getElementById("fileIcon");

const imagePreview = document.getElementById("imagePreview");
const removeFile = document.getElementById("removeFile");
const uploadBtn = document.getElementById("uploadBtn");
const llmBtn = document.getElementById("llmBtn");
const status = document.getElementById("status");

const copyBtn = document.getElementById("copyBtn");
const resultText = document.getElementById("resultText");
const iconCopy = document.getElementById("iconCopy");
const iconCheck = document.getElementById("iconCheck");

let selectedFile = null;
let previewUrl = null;
let current_response=null;
llmBtn.disabled = true;

const allowedTypes = [
    "image/png",
    "image/jpeg",
    "application/pdf"
];

function handleFile(file) {

    if (!file) return;

    // Validate file type
    if (!allowedTypes.includes(file.type)) {
        alert("Only PNG, JPG, JPEG and PDF files are allowed.");
        return;
    }

    // Validate file size (10 MB)
    if (file.size > 10 * 1024 * 1024) {
        alert("File size must be less than 10 MB.");
        return;
    }

    clearPreview();

    selectedFile = file;

    fileName.textContent = file.name;
    fileSize.textContent =
        (file.size / (1024 * 1024)).toFixed(2) + " MB";

    fileIcon.textContent =
        file.type === "application/pdf" ? "📕" : "🖼️";

    filePreview.classList.remove("hidden");

    // Preview image files
    if (file.type.startsWith("image/")) {

        previewUrl = URL.createObjectURL(file);

        const img = document.createElement("img");
        img.src = previewUrl;
        img.alt = "Selected image preview";

        imagePreview.appendChild(img);
    }

    uploadBtn.disabled = false;
    status.textContent = "";
}

// File picker
fileInput.addEventListener("change", (event) => {
    handleFile(event.target.files[0]);
});

// Drag over
dropArea.addEventListener("dragover", (event) => {
    event.preventDefault();
    dropArea.classList.add("dragover");
});

// Drag leave
dropArea.addEventListener("dragleave", () => {
    dropArea.classList.remove("dragover");
});

// Drop file
dropArea.addEventListener("drop", (event) => {
    event.preventDefault();

    dropArea.classList.remove("dragover");

    const file = event.dataTransfer.files[0];

    handleFile(file);
});

// Clear selected file
function clearPreview() {

    if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        previewUrl = null;
    }

    imagePreview.innerHTML = "";
}

// Remove file
removeFile.addEventListener("click", () => {

    selectedFile = null;

    clearPreview();

    filePreview.classList.add("hidden");
    uploadBtn.disabled = true;

    fileInput.value = "";
    status.textContent = "";
});
copyBtn.addEventListener("click", async () => {
    if (!resultText.value) return;

    try {
        await navigator.clipboard.writeText(resultText.value);

        iconCopy.classList.add("hidden");
        iconCheck.classList.remove("hidden");

        setTimeout(() => {
            iconCopy.classList.remove("hidden");
            iconCheck.classList.add("hidden");
        }, 2000);
    } catch (err) {
        console.error("Failed to copy text:", err);
    }
});
uploadBtn.addEventListener("click", async () => {

    if (!selectedFile) return;

    // Prepare file for backend
    const formData = new FormData();
    formData.append("file", selectedFile);

    // Update UI
    uploadBtn.disabled = true;
    uploadBtn.textContent = "Processing...";
    status.textContent = "Extracting text from your document...";
    status.style.color = "#2563eb";

    try {

        const response = await fetch(
            "/extract",
            {
                method: "POST",
                body: formData
            }
        );

        const data = await response.json();
        
        if (!response.ok) {
            throw new Error(data.detail || "OCR processing failed");
        }
        current_response=data.extracted_text;

        // Display extracted text
        document.getElementById("resultSection")
            .classList.remove("hidden");

        document.getElementById("resultText").value =
            data.extracted_text;

        status.textContent = "✓ Text extracted successfully!";
        status.style.color = "green";

    } catch (error) {

        status.textContent = "Error: " + error.message;
        status.style.color = "red";

    }
    finally {
        uploadBtn.disabled = false;
        uploadBtn.textContent = "Extract Text";
        llmBtn.disabled = !current_response;
    }

});
llmBtn.addEventListener("click", async () => {
    if(!current_response)return;
    llmBtn.disabled=true
    const formData=new FormData();
    formData.append("content",current_response);
    llmBtn.textContent = " Processing..."
    status.textContent = "Requesting LLM to Reduce Noise...";
    status.style.color = "#2563eb";
    document.getElementById("resultText").value = "";
    
    try{ 
        const response = await fetch(
            "/llm",
            {
                method: "POST",
                body: formData
            }
        );
    
        const data = await response.json()
        if(!response.ok){
            throw new Error(data.detail || "LLM Processing Failed");
        }
        document.getElementById("resultText").value =
            data.deciphered_text;
        status.textContent = "✓ Noise Removed successfully!";
        status.style.color = "green";
    }
    catch(error){
        status.textContent="Error :"+ error.message;
        status.style.color="red";
    }
    finally{
        llmBtn.disabled=false;
        llmBtn.textContent="Remove Noise";
    }
});

