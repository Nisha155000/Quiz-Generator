import json
import re
import random
import requests
from typing import List, Dict, Any, Optional

from document_processor import DocumentProcessor


class QuizEngine:
    """
    RAG & Ollama-powered Quiz Generator Engine.
    Uses document context retrieved from DocumentProcessor, builds prompts for local Ollama LLMs,
    and returns validated MCQ JSON datasets.
    """

    def __init__(self, document_processor: DocumentProcessor, ollama_url: str = "http://localhost:11434"):
        self.doc_processor = document_processor
        self.ollama_url = ollama_url.rstrip("/")

    def get_available_models(self) -> List[str]:
        """Fetches list of downloaded/available Ollama models from local daemon."""
        try:
            resp = requests.get(f"{self.ollama_url}/api/tags", timeout=0.5)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", [])]
                return models
        except Exception:
            pass
        return []

    def generate_quiz(
        self,
        file_id: str,
        num_questions: int = 5,
        difficulty: str = "Medium",
        model: str = "llama3.2:1b",
        topic: str = ""
    ) -> Dict[str, Any]:
        """
        Generates a quiz from the uploaded document using RAG context retrieval and Ollama LLM.
        """
        doc = self.doc_processor.get_document(file_id)
        if not doc:
            raise ValueError("Invalid Document ID")

        # Retrieve relevant text chunks for context
        top_k = max(3, min(num_questions * 2, 8))
        context_chunks = self.doc_processor.get_relevant_chunks(file_id, query=topic, top_k=top_k)
        combined_context = "\n\n--- DOCUMENT CHUNK ---\n\n".join(context_chunks)

        # Truncate context if extremely large to fit standard LLM context window
        if len(combined_context) > 12000:
            combined_context = combined_context[:12000]

        # Check installed models
        available_models = self.get_available_models()
        
        # If user model isn't exact match, look for prefix match (e.g. 'llama3.2' matches 'llama3.2:1b')
        selected_model = None
        if available_models:
            if model in available_models:
                selected_model = model
            else:
                for m in available_models:
                    if model in m or m in model:
                        selected_model = m
                        break
                if not selected_model:
                    selected_model = available_models[0]

        questions = []
        generation_source = "Ollama LLM"

        if selected_model:
            try:
                questions = self._call_ollama_for_mcqs(
                    context=combined_context,
                    num_questions=num_questions,
                    difficulty=difficulty,
                    model=selected_model,
                    topic=topic
                )
            except Exception as e:
                print(f"[QuizEngine] Ollama generation attempt failed: {e}. Switching to heuristic fallback.")
                questions = []

        # Fallback question generator if LLM is unavailable or downloading
        if not questions:
            generation_source = "Smart Context Extractor (Fallback)"
            questions = self._heuristic_fallback_generator(
                doc_text=doc["raw_text"],
                chunks=context_chunks,
                num_questions=num_questions,
                difficulty=difficulty
            )

        return {
            "quiz_id": f"quiz_{file_id}_{random.randint(1000, 9999)}",
            "document_title": doc["filename"],
            "topic": topic or "General Document Concepts",
            "difficulty": difficulty,
            "total_questions": len(questions),
            "model_used": selected_model or "Heuristic RAG Fallback",
            "generation_source": generation_source,
            "questions": questions
        }

    def _call_ollama_for_mcqs(
        self,
        context: str,
        num_questions: int,
        difficulty: str,
        model: str,
        topic: str
    ) -> List[Dict[str, Any]]:
        """Constructs prompt and queries Ollama API for structured MCQ JSON."""
        
        topic_instruction = f"Focus particularly on key concepts related to '{topic}'." if topic else ""

        system_prompt = (
            "You are an expert assessment creator and teacher. "
            "Your task is to analyze the provided document content and generate high-quality Multiple-Choice Questions (MCQs).\n"
            "CRITICAL INSTRUCTION: You MUST reply ONLY with a valid JSON array of objects. Do NOT include markdown around the JSON, no intro text, no explanatory text.\n\n"
            "JSON Format required:\n"
            "[\n"
            "  {\n"
            '    "id": 1,\n'
            '    "question": "Clear, precise question text based ONLY on the context?",\n'
            '    "options": {\n'
            '      "A": "First option",\n'
            '      "B": "Second option",\n'
            '      "C": "Third option",\n'
            '      "D": "Fourth option"\n'
            "    },\n"
            '    "answer": "A",\n'
            '    "explanation": "Detailed explanation of why A is correct based on document content.",\n'
            '    "difficulty": "' + difficulty + '"\n'
            "  }\n"
            "]"
        )

        user_prompt = (
            f"Generate exactly {num_questions} Multiple Choice Questions (MCQs) of {difficulty} difficulty level based on the document context below. {topic_instruction}\n\n"
            f"--- DOCUMENT CONTEXT ---\n{context}\n------------------------\n\n"
            "Respond strictly with the JSON array containing questions, options A, B, C, D, correct answer key, explanation, and difficulty."
        )

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": False,
            "options": {
                "temperature": 0.3,
                "top_p": 0.9
            }
        }

        resp = requests.post(f"{self.ollama_url}/api/chat", json=payload, timeout=2)
        if resp.status_code != 200:
            raise RuntimeError(f"Ollama returned HTTP {resp.status_code}: {resp.text}")

        response_json = resp.json()
        message_content = response_json.get("message", {}).get("content", "")

        return self._clean_and_parse_json(message_content, num_questions)

    def _clean_and_parse_json(self, raw_text: str, expected_count: int) -> List[Dict[str, Any]]:
        """Parses and sanitizes LLM output into validated question objects."""
        # Strip markdown fences if present
        clean_text = raw_text.strip()
        if "```json" in clean_text:
            clean_text = clean_text.split("```json")[1].split("```")[0].strip()
        elif "```" in clean_text:
            clean_text = clean_text.split("```")[1].split("```")[0].strip()

        # Find array pattern using regex
        match = re.search(r"\[.*\]", clean_text, re.DOTALL)
        if match:
            clean_text = match.group(0)

        parsed_items = json.loads(clean_text)
        if not isinstance(parsed_items, list):
            raise ValueError("LLM output is not a JSON list")

        validated_questions = []
        for idx, q in enumerate(parsed_items, start=1):
            if not isinstance(q, dict):
                continue

            question_text = q.get("question") or f"Question {idx}"
            options = q.get("options", {})

            # Standardize options format
            if isinstance(options, list) and len(options) >= 4:
                options_dict = {"A": str(options[0]), "B": str(options[1]), "C": str(options[2]), "D": str(options[3])}
            elif isinstance(options, dict):
                options_dict = {
                    "A": str(options.get("A", "Option A")),
                    "B": str(options.get("B", "Option B")),
                    "C": str(options.get("C", "Option C")),
                    "D": str(options.get("D", "Option D"))
                }
            else:
                options_dict = {
                    "A": "True / Primary Statement",
                    "B": "Secondary Alternative",
                    "C": "Partial Implementation",
                    "D": "None of the above"
                }

            answer = str(q.get("answer", "A")).upper().strip()
            if answer not in ["A", "B", "C", "D"]:
                # If answer given as text matching option value, find matching key
                found_key = "A"
                for k, v in options_dict.items():
                    if answer.lower() in v.lower():
                        found_key = k
                        break
                answer = found_key

            validated_questions.append({
                "id": idx,
                "question": question_text,
                "options": options_dict,
                "answer": answer,
                "explanation": q.get("explanation", "The answer is derived directly from the document context."),
                "difficulty": q.get("difficulty", "Medium")
            })

        return validated_questions

    def _heuristic_fallback_generator(
        self,
        doc_text: str,
        chunks: List[str],
        num_questions: int,
        difficulty: str
    ) -> List[Dict[str, Any]]:
        """Fallback question generator when Ollama model is downloading or offline."""
        sentences = []
        for chunk in chunks:
            # Extract meaningful declarative sentences
            raw_sents = re.split(r'(?<=[.!?]) +', chunk)
            for s in raw_sents:
                clean_s = s.strip()
                if len(clean_s) > 35 and len(clean_s) < 200:
                    sentences.append(clean_s)

        if not sentences:
            sentences = ["The document provides fundamental information regarding candidate evaluation and technical assessment."]

        questions = []
        sample_count = min(num_questions, len(sentences))
        selected_sents = random.sample(sentences, sample_count)

        for idx, sentence in enumerate(selected_sents, start=1):
            words = sentence.split()
            if len(words) > 5:
                # Pick a key term to blank out for cloze question
                key_index = max(1, len(words) // 2)
                target_word = re.sub(r'[^\w\s]', '', words[key_index])
                blanked_sentence = sentence.replace(target_word, "______", 1)

                correct_opt = target_word.capitalize()
                distractors = ["Analysis", "Framework", "Methodology", "Optimization", "System", "Integration", "Protocol"]
                random_distractors = [d for d in distractors if d.lower() != target_word.lower()][:3]
                
                all_opts = [correct_opt] + random_distractors
                random.shuffle(all_opts)

                opt_keys = ["A", "B", "C", "D"]
                opt_map = {opt_keys[i]: all_opts[i] for i in range(4)}
                correct_key = [k for k, v in opt_map.items() if v == correct_opt][0]

                q_obj = {
                    "id": idx,
                    "question": f"Fill in the blank based on the document: '{blanked_sentence}'",
                    "options": opt_map,
                    "answer": correct_key,
                    "explanation": f"According to the document context: '{sentence}'.",
                    "difficulty": difficulty
                }
            else:
                q_obj = {
                    "id": idx,
                    "question": f"Which statement accurately reflects the document details?",
                    "options": {
                        "A": sentence,
                        "B": "The document explicitly refutes this concept.",
                        "C": "This concept only applies to legacy systems.",
                        "D": "None of the above statements are supported."
                    },
                    "answer": "A",
                    "explanation": f"Direct quote from document: '{sentence}'.",
                    "difficulty": difficulty
                }

            questions.append(q_obj)

        return questions
