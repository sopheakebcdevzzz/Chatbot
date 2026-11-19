import React, { useState, useRef, useEffect } from "react";
import { v4 as uuidv4 } from "uuid";
import ReactMarkdown from "react-markdown";
import { db } from "./firebase";
import { collection, getDocs } from "firebase/firestore";
import "./ChatbotPopup.css";

const ChatbotPopup = ({ onClose }) => {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const chatEndRef = useRef(null);
  const [userId, setUserId] = useState("");
  const [loading, setLoading] = useState(false);
  const [faqs, setFaqs] = useState([]);
  const [randomFaqs, setRandomFaqs] = useState([]);

  // Scroll to bottom of chat
  const scrollToBottom = () => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  // Generate unique session ID
  useEffect(() => {
    setUserId(uuidv4());
  }, []);

  // Load FAQs from Firestore
  useEffect(() => {
    let isMounted = true;
    const loadFaqs = async () => {
      try {
        const querySnapshot = await getDocs(collection(db, "faqs"));
        if (isMounted) {
          const faqList = querySnapshot.docs.map((doc) => doc.data().question);
          setFaqs(faqList);
          setRandomFaqs(getRandomItems(faqList, 4));
        }
      } catch (err) {
        if (isMounted) {
          console.error("Failed to load FAQs:", err);
          setRandomFaqs([]);
        }
      }
    };
    loadFaqs();
    return () => {
      isMounted = false;
    };
  }, []);

  // Helper: Get N random items from array
  const getRandomItems = (arr, count) => {
    const shuffled = [...arr].sort(() => 0.5 - Math.random());
    return shuffled.slice(0, count);
  };

  // Format bot response
  const formatBotText = (text) => {
  return text.replace(/\s+/g, " ").trim(); // keep it as a continuous paragraph
};

  



 const sendMessage = async (customInput = null) => {
    const textToSend = customInput !== null ? customInput : input;
    if (!textToSend.trim()) return;

    const userMessage = { sender: "user", text: textToSend };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");

    let botMessage = { sender: "bot", text: "" };
    setMessages((prev) => [...prev, botMessage]);

    setLoading(true);

    try {
      const response = await fetch("http://localhost:8000/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: userId, message: textToSend }),
      });

      if (!response.body) throw new Error("No response body");

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let newText = "";
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let lines = buffer.split("\n\n");
        buffer = lines.pop();

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const chunkText = line.slice("data: ".length);
            if (loading) setLoading(false);
            console.log("recieved: "+chunkText)
            newText += chunkText;

            const formattedText = formatBotText(newText);

            setMessages((prev) => {
              const updated = [...prev];
              updated[updated.length - 1].text = formattedText;
              return updated;
            });
          }
        }
        scrollToBottom();
      }

      setLoading(false);
    } catch (err) {
      setLoading(false);
      console.error("Streaming chat error:", err);
      setMessages((prev) => [
        ...prev.slice(0, -1),
        { sender: "bot", text: "Sorry, something went wrong." },
      ]);
    }
  };

  return (
    <div className="chatbot-popup">
      <div className="chat-header">
        <div className="header-content">
          <div className="chat-title">RUPP AI Assistant</div>
          <button onClick={onClose} className="close-btn">
            &times;
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {messages.map((msg, index) => (
          <div key={index} className={`message ${msg.sender}`}>
            <div className="message-content">
              <div className={`message-bubble ${msg.sender}`}>
                <ReactMarkdown>{msg.text}</ReactMarkdown>
              </div>
            </div>
          </div>
        ))}

        {loading && (
          <div className="message bot">
            <div className="message-content">
              <div className="message-bubble bot">
                <div className="typing-indicator">
                  <span></span>
                  <span></span>
                  <span></span>
                </div>
              </div>
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      <div className="faq-section">
        <div className="faq-header">
          <span>Quick Questions:</span>
          <button
            onClick={() => setRandomFaqs(getRandomItems(faqs, 4))}
            className="refresh-btn"
            title="Refresh suggestions"
          >
            <svg viewBox="0 0 24 24" width="18" height="18">
              <path d="M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z" />
            </svg>
          </button>
        </div>
        <div className="faq-grid">
          {randomFaqs.map((question, idx) => (
            <button
              key={idx}
              onClick={() => sendMessage(question)}
              className="faq-item"
            >
              {question}
            </button>
          ))}
        </div>
      </div>

      <div className="chat-input-area">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
          placeholder="Type your question..."
          disabled={loading}
          autoFocus
        />
        <button
          onClick={() => sendMessage()}
          className="send-btn"
          disabled={loading || !input.trim()}
        >
          <svg viewBox="0 0 24 24" width="20" height="20">
            <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
          </svg>
        </button>
      </div>
    </div>
  );
};

export default ChatbotPopup;
