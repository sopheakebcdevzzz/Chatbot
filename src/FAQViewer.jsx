import { useEffect, useState } from "react";
import { db } from "./firebase"; // Adjust path as needed
import { collection, getDocs } from "firebase/firestore";

export default function FAQQuickQuestions({ onSend }) {
  const [faqs, setFaqs] = useState([]);
  const [disabled, setDisabled] = useState(false);

  useEffect(() => {
    const loadFaqs = async () => {
      try {
        const querySnapshot = await getDocs(collection(db, "faqs"));
        const questions = querySnapshot.docs.map((doc) => doc.data().question);
        setFaqs(questions);
      } catch (err) {
        console.error("Failed to load FAQs from Firebase", err);
      }
    };
    loadFaqs();
  }, []);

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