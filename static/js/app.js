/**
 * AI QUIZ GENERATOR - FRONTEND JAVASCRIPT CONTROLLER
 */

document.addEventListener('DOMContentLoaded', () => {
    // App State
    const state = {
        activeFileId: null,
        activeFileName: null,
        numQuestions: 5,
        difficulty: 'Medium',
        selectedModel: 'llama3.2:1b',
        currentQuiz: null,
        userAnswers: {},
        isSubmitted: false
    };

    // DOM Elements
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const uploadStatus = document.getElementById('uploadStatus');
    const fileName = document.getElementById('fileName');
    const fileStats = document.getElementById('fileStats');
    const removeFileBtn = document.getElementById('removeFileBtn');

    const numQuestionsRange = document.getElementById('numQuestionsRange');
    const questionCountVal = document.getElementById('questionCountVal');
    const segmentBtns = document.querySelectorAll('.segment-btn');
    const modelSelect = document.getElementById('modelSelect');
    const topicInput = document.getElementById('topicInput');
    const generateBtn = document.getElementById('generateBtn');

    const placeholderCard = document.getElementById('placeholderCard');
    const loadingCard = document.getElementById('loadingCard');
    const workspaceCard = document.getElementById('workspaceCard');

    const tabTakeQuiz = document.getElementById('tabTakeQuiz');
    const tabEditExport = document.getElementById('tabEditExport');
    const tabContentQuiz = document.getElementById('tabContentQuiz');
    const tabContentReview = document.getElementById('tabContentReview');

    const quizQuestionsList = document.getElementById('quizQuestionsList');
    const reviewQuestionsList = document.getElementById('reviewQuestionsList');
    const submitQuizBtn = document.getElementById('submitQuizBtn');
    const scoreBanner = document.getElementById('scoreBanner');
    const scorePercent = document.getElementById('scorePercent');
    const scoreHeadline = document.getElementById('scoreHeadline');
    const scoreSubline = document.getElementById('scoreSubline');
    const retryQuizBtn = document.getElementById('retryQuizBtn');
    const quizMetaBadge = document.getElementById('quizMetaBadge');

    const exportPdfBtn = document.getElementById('exportPdfBtn');
    const exportCsvBtn = document.getElementById('exportCsvBtn');
    const exportJsonBtn = document.getElementById('exportJsonBtn');

    // 1. Initialize API Checks
    fetchAvailableModels();

    function fetchAvailableModels() {
        fetch('/api/models')
            .then(res => res.json())
            .then(data => {
                if (data.models && data.models.length > 0) {
                    modelSelect.innerHTML = '';
                    data.models.forEach(m => {
                        const opt = document.createElement('option');
                        opt.value = m;
                        opt.textContent = m;
                        if (m.includes('llama3.2')) opt.selected = true;
                        modelSelect.appendChild(opt);
                    });
                }
            })
            .catch(err => console.warn("Could not fetch models:", err));
    }

    // 2. Drag & Drop Event Listeners
    dropZone.addEventListener('click', () => fileInput.click());
    
    ['dragenter', 'dragover'].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
        });
    });

    dropZone.addEventListener('drop', (e) => {
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFileUpload(files[0]);
        }
    });

    fileInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFileUpload(e.target.files[0]);
        }
    });

    removeFileBtn.addEventListener('click', () => {
        state.activeFileId = null;
        state.activeFileName = null;
        uploadStatus.style.display = 'none';
        dropZone.style.display = 'block';
        generateBtn.disabled = true;
        fileInput.value = '';
    });

    function handleFileUpload(file) {
        const formData = new FormData();
        formData.append('file', file);

        dropZone.style.display = 'none';
        uploadStatus.style.display = 'block';
        fileName.textContent = file.name;
        fileStats.textContent = 'Parsing & Chunking Document...';

        fetch('/api/upload', {
            method: 'POST',
            body: formData
        })
        .then(async res => {
            const data = await res.json();
            if (!res.ok) {
                throw new Error(data.error || "Upload failed.");
            }
            return data;
        })
        .then(data => {
            state.activeFileId = data.file_id;
            state.activeFileName = data.filename;
            fileStats.textContent = `${data.chunk_count} Context Chunks • ${data.word_count} Words`;
            generateBtn.disabled = false;
        })
        .catch(err => {
            alert("Error uploading file: " + err.message);
            removeFileBtn.click();
        });
    }

    // 3. Config Listeners
    numQuestionsRange.addEventListener('input', (e) => {
        state.numQuestions = parseInt(e.target.value);
        questionCountVal.textContent = state.numQuestions;
    });

    segmentBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            segmentBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.difficulty = btn.getAttribute('data-value');
        });
    });

    modelSelect.addEventListener('change', (e) => {
        state.selectedModel = e.target.value;
    });

    // 4. Quiz Generation
    generateBtn.addEventListener('click', () => {
        if (!state.activeFileId) return;

        placeholderCard.style.display = 'none';
        workspaceCard.style.display = 'none';
        loadingCard.style.display = 'block';

        const payload = {
            file_id: state.activeFileId,
            num_questions: state.numQuestions,
            difficulty: state.difficulty,
            model: modelSelect.value || state.selectedModel,
            topic: topicInput.value
        };

        fetch('/api/generate-quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
        .then(res => {
            if (!res.ok) throw new Error("Failed to generate quiz.");
            return res.json();
        })
        .then(data => {
            state.currentQuiz = data;
            state.userAnswers = {};
            state.isSubmitted = false;

            loadingCard.style.display = 'none';
            workspaceCard.style.display = 'block';

            quizMetaBadge.textContent = `${data.total_questions} Questions • ${data.difficulty} • Source: ${data.generation_source}`;

            renderInteractiveQuiz(data);
            renderReviewEditor(data);
        })
        .catch(err => {
            loadingCard.style.display = 'none';
            placeholderCard.style.display = 'block';
            alert("Quiz Generation Error: " + err.message);
        });
    });

    // 5. Render Interactive Quiz Mode
    function renderInteractiveQuiz(quiz) {
        scoreBanner.style.display = 'none';
        submitQuizBtn.style.display = 'inline-flex';
        quizQuestionsList.innerHTML = '';

        quiz.questions.forEach((q, idx) => {
            const card = document.createElement('div');
            card.className = 'mcq-card';
            card.setAttribute('data-id', q.id);

            const optionsHtml = Object.keys(q.options).map(key => `
                <button class="option-btn" data-key="${key}">
                    <span class="option-key">${key}</span>
                    <span class="option-text">${escapeHtml(q.options[key])}</span>
                </button>
            `).join('');

            card.innerHTML = `
                <div class="mcq-header">
                    <span class="mcq-number">Q${idx + 1}</span>
                    <div class="mcq-question-text">${escapeHtml(q.question)}</div>
                </div>
                <div class="mcq-options-grid">
                    ${optionsHtml}
                </div>
                <div class="explanation-box" style="display: none;" id="exp_${q.id}">
                    <strong>Explanation:</strong> ${escapeHtml(q.explanation)}
                </div>
            `;

            // Option Select Logic
            const optionBtns = card.querySelectorAll('.option-btn');
            optionBtns.forEach(btn => {
                btn.addEventListener('click', () => {
                    if (state.isSubmitted) return;
                    optionBtns.forEach(b => b.classList.remove('selected'));
                    btn.classList.add('selected');
                    state.userAnswers[q.id] = btn.getAttribute('data-key');
                });
            });

            quizQuestionsList.appendChild(card);
        });
    }

    // 6. Submit Assessment Logic
    submitQuizBtn.addEventListener('click', () => {
        if (!state.currentQuiz) return;
        state.isSubmitted = true;

        let correctCount = 0;
        const total = state.currentQuiz.questions.length;

        state.currentQuiz.questions.forEach(q => {
            const card = quizQuestionsList.querySelector(`[data-id="${q.id}"]`);
            const selectedKey = state.userAnswers[q.id];
            const correctKey = q.answer;

            const expBox = document.getElementById(`exp_${q.id}`);
            if (expBox) expBox.style.display = 'block';

            if (selectedKey === correctKey) {
                correctCount++;
            }

            const optionBtns = card.querySelectorAll('.option-btn');
            optionBtns.forEach(btn => {
                const key = btn.getAttribute('data-key');
                if (key === correctKey) {
                    btn.classList.add('correct');
                } else if (key === selectedKey && selectedKey !== correctKey) {
                    btn.classList.add('incorrect');
                }
            });
        });

        const scorePct = Math.round((correctCount / total) * 100);
        scorePercent.textContent = `${scorePct}%`;
        scoreHeadline.textContent = scorePct >= 80 ? "Outstanding Assessment Result!" : (scorePct >= 50 ? "Good Attempt!" : "Review Required");
        scoreSubline.textContent = `You correctly answered ${correctCount} out of ${total} questions.`;

        scoreBanner.style.display = 'block';
        submitQuizBtn.style.display = 'none';
        window.scrollTo({ top: workspaceCard.offsetTop - 20, behavior: 'smooth' });
    });

    retryQuizBtn.addEventListener('click', () => {
        if (state.currentQuiz) {
            state.userAnswers = {};
            state.isSubmitted = false;
            renderInteractiveQuiz(state.currentQuiz);
        }
    });

    // 7. Render Review Editor Tab
    function renderReviewEditor(quiz) {
        reviewQuestionsList.innerHTML = '';
        quiz.questions.forEach((q, idx) => {
            const div = document.createElement('div');
            div.className = 'review-item';
            div.innerHTML = `
                <div class="review-item-header">
                    <span class="mcq-number">Q${idx + 1}</span>
                    <input type="text" class="form-input review-q-input" value="${escapeHtml(q.question)}">
                </div>
                <div class="review-options-grid">
                    <div><strong>A:</strong> ${escapeHtml(q.options.A)}</div>
                    <div><strong>B:</strong> ${escapeHtml(q.options.B)}</div>
                    <div><strong>C:</strong> ${escapeHtml(q.options.C)}</div>
                    <div><strong>D:</strong> ${escapeHtml(q.options.D)}</div>
                </div>
                <div><span class="file-stats">Correct Answer: <strong>${q.answer}</strong></span></div>
            `;
            reviewQuestionsList.appendChild(div);
        });
    }

    // 8. Tab Switchers
    tabTakeQuiz.addEventListener('click', () => {
        tabTakeQuiz.classList.add('active');
        tabEditExport.classList.remove('active');
        tabContentQuiz.style.display = 'flex';
        tabContentReview.style.display = 'none';
    });

    tabEditExport.addEventListener('click', () => {
        tabEditExport.classList.add('active');
        tabTakeQuiz.classList.remove('active');
        tabContentReview.style.display = 'flex';
        tabContentQuiz.style.display = 'none';
    });

    // 9. Exports
    exportPdfBtn.addEventListener('click', () => triggerExport('/api/export-pdf'));
    exportCsvBtn.addEventListener('click', () => triggerExport('/api/export-csv'));
    exportJsonBtn.addEventListener('click', () => triggerExport('/api/export-json'));

    function triggerExport(endpoint) {
        if (!state.currentQuiz) return;
        fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(state.currentQuiz)
        })
        .then(res => res.blob())
        .then(blob => {
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            const ext = endpoint.split('-')[1];
            a.download = `Quiz_Assessment.${ext}`;
            document.body.appendChild(a);
            a.click();
            a.remove();
        })
        .catch(err => alert("Export failed: " + err.message));
    }

    function escapeHtml(str) {
        if (!str) return '';
        return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
});
