import { useEffect, useState } from "react";

export default function FAQQuickQuestions({ onSend }) {
  const [faqs, setFaqs] = useState([]);
  const [disabled, setDisabled] = useState(false);
  const apiUrl = import.meta.env.VITE_API_URL || "http://localhost:8001";

  useEffect(() => {
    const loadFaqs = async () => {
      try {
        const response = await fetch(`${apiUrl}/faqs`);
        if (!response.ok) throw new Error(`FAQ request failed (${response.status}).`);
        setFaqs(await response.json());
      } catch (err) {
        console.error("Failed to load local FAQ suggestions", err);
      }
    };
    loadFaqs();
  }, [apiUrl]);

  const handleClick = async (question) => {
    if (disabled) return;
    setDisabled(true);
    await onSend(question);
    setDisabled(false);
  };

  return (
    <div className="flex flex-wrap gap-2 mt-4">
      {faqs.map((q, idx) => (
        <button
          key={idx}
          onClick={() => handleClick(q)}
          disabled={disabled}
          className="text-sm px-3 py-2 bg-gray-100 text-gray-700 rounded-xl hover:bg-blue-100 transition-all duration-200 border border-gray-300"
        >
          {q}
        </button>
      ))}
    </div>
  );
}