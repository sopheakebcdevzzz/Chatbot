import React, { useState, useRef, useEffect, useCallback } from "react";
import { v4 as uuidv4 } from "uuid";
import ReactMarkdown from "react-markdown";
import "./ChatbotPopup.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8001";
const MAX_MESSAGE_LENGTH = 2000;
const FAQ_COUNT = 4;

const ChatbotPopup = ({ onClose }) => {
  // Generate a persistent conversation ID for this browser tab.
  const [userId, setUserId] = useState(() => {
    let savedId = sessionStorage.getItem("rupp_chat_user_id");

    if (!savedId) {
      savedId = uuidv4();
      sessionStorage.setItem("rupp_chat_user_id", savedId);
    }

    return savedId;
  });

  const [messages, setMessages] = useState(() => {
    try {
      const savedMessages = sessionStorage.getItem("rupp_chat_messages");
      return savedMessages ? JSON.parse(savedMessages) : [];
    } catch {
      return [];
    }
  });

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [faqs, setFaqs] = useState([]);
  const [randomFaqs, setRandomFaqs] = useState([]);
  const [error, setError] = useState("");

  const chatEndRef = useRef(null);
  const inputRef = useRef(null);
  const abortRef = useRef(null);

  // --------------------------------------------------
  // Scroll to bottom
  // --------------------------------------------------

  const scrollToBottom = useCallback(() => {
    chatEndRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, waiting, scrollToBottom]);

  // --------------------------------------------------
  // Save conversation locally
  // --------------------------------------------------

  useEffect(() => {
    try {
      sessionStorage.setItem(
        "rupp_chat_messages",
        JSON.stringify(messages)
      );
    } catch (err) {
      console.error("Could not save chat history:", err);
    }
  }, [messages]);

  // --------------------------------------------------
  // Cleanup streaming request
  // --------------------------------------------------

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  // --------------------------------------------------
  // Load FAQ suggestions
  // --------------------------------------------------

  const getRandomItems = (arr, count) => {
    const shuffled = [...arr];

    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }

    return shuffled.slice(0, count);
  };

  useEffect(() => {
    let isMounted = true;

    const loadFaqs = async () => {
      try {
        const response = await fetch(`${API_URL}/faqs`);

        if (!response.ok) {
          throw new Error(`FAQ request failed: ${response.status}`);
        }

        const data = await response.json();

        if (isMounted && Array.isArray(data)) {
          setFaqs(data);
          setRandomFaqs(getRandomItems(data, FAQ_COUNT));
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

  // --------------------------------------------------
  // Start a new conversation
  // --------------------------------------------------

  const startNewConversation = () => {
    if (loading) {
      abortRef.current?.abort();
    }

    const newId = uuidv4();

    sessionStorage.setItem("rupp_chat_user_id", newId);
    sessionStorage.removeItem("rupp_chat_messages");

    setUserId(newId);
    setMessages([]);
    setInput("");
    setError("");
    setLoading(false);
    setWaiting(false);

    abortRef.current = null;

    inputRef.current?.focus();
  };

  // --------------------------------------------------
  // Stop generating
  // --------------------------------------------------

  const stopGenerating = () => {
    abortRef.current?.abort();
    abortRef.current = null;

    setLoading(false);
    setWaiting(false);
  };

  // --------------------------------------------------
  // Send message
  // --------------------------------------------------

  const sendMessage = async (customInput = null) => {
    if (loading) return;

    const textToSend = (
      customInput !== null ? customInput : input
    ).trim();

    if (!textToSend || textToSend.length > MAX_MESSAGE_LENGTH) {
      return;
    }

    setError("");

    const botMessageId = uuidv4();

    const userMessage = {
      id: uuidv4(),
      sender: "user",
      text: textToSend,
      timestamp: new Date().toISOString(),
    };

    const botMessage = {
      id: botMessageId,
      sender: "bot",
      text: "",
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [
      ...prev,
      userMessage,
      botMessage,
    ]);

    setInput("");
    setLoading(true);
    setWaiting(true);

    abortRef.current?.abort();

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify({
          user_id: userId,
          message: textToSend,
        }),
        signal: controller.signal,
      });

      if (!response.ok) {
        let errorMessage = `Assistant error (${response.status})`;

        try {
          const errorBody = await response.json();
          errorMessage = errorBody?.detail || errorMessage;
        } catch {
          // Keep the default error message.
        }

        throw new Error(errorMessage);
      }

      if (!response.body) {
        throw new Error("The server returned an empty response.");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");

      let buffer = "";
      let completeText = "";

      // Update the bot message while receiving streaming chunks.
      const updateBotMessage = (text) => {
        setMessages((prev) =>
          prev.map((message) =>
            message.id === botMessageId
              ? { ...message, text }
              : message
          )
        );
      };

      // Process one SSE event.
      const processEvent = (event) => {
        const dataLines = event
          .split(/\r?\n/)
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trimStart());

        if (!dataLines.length) return;

        const data = dataLines.join("\n");

        if (!data || data === "[DONE]") return;

        let chunk;

        try {
          chunk = JSON.parse(data);
        } catch {
          chunk = data;
        }

        if (chunk && typeof chunk === "object") {
          if (chunk.error) {
            throw new Error(chunk.error);
          }

          // Ignore non-text SSE events.
          return;
        }

        if (typeof chunk !== "string") return;

        setWaiting(false);

        completeText += chunk;
        updateBotMessage(completeText);
      };

      // Read the response stream.
      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, {
          stream: true,
        });

        const events = buffer.split(/\r?\n\r?\n/);

        buffer = events.pop() || "";

        for (const event of events) {
          processEvent(event);
        }
      }

      // Process remaining decoder data.
      buffer += decoder.decode();

      if (buffer.trim()) {
        processEvent(buffer);
      }

      // Handle an empty response.
      if (!completeText.trim()) {
        updateBotMessage(
          "I couldn't generate a response. Please try again."
        );
      }
    } catch (err) {
      if (err.name === "AbortError") {
        return;
      }

      console.error("Chat error:", err);

      const friendlyMessage =
        "Sorry, I couldn't connect to the RUPP AI Assistant. Please check your connection and try again.";

      setError("Unable to connect to the assistant.");

      setMessages((prev) =>
        prev.map((message) =>
          message.id === botMessageId
            ? {
                ...message,
                text: friendlyMessage,
              }
            : message
        )
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }

      setWaiting(false);
      setLoading(false);
    }
  };

  // --------------------------------------------------
  // Keyboard handling
  // --------------------------------------------------

  const handleKeyDown = (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  };

  // --------------------------------------------------
  // Render
  // --------------------------------------------------

  return (
    <div className="chatbot-popup">

      {/* Header */}
      <div className="chat-header">
        <div className="header-content">

          <div className="chat-title">
            <div>RUPP AI Assistant</div>
            <small>Royal University of Phnom Penh</small>
          </div>

          <div className="header-actions">

            <button
              type="button"
              onClick={startNewConversation}
              className="new-chat-btn"
              disabled={loading}
              title="Start a new conversation"
              aria-label="Start a new conversation"
            >
              + New
            </button>

            {onClose && (
              <button
                type="button"
                onClick={onClose}
                className="close-btn"
                aria-label="Close chatbot"
              >
                &times;
              </button>
            )}

          </div>
        </div>
      </div>

      {/* Messages */}
      <div className="chat-messages">

        {/* Welcome screen */}
        {messages.length === 0 && (
          <div className="welcome-screen">

            <div className="welcome-icon">
              🎓
            </div>

            <h3>Welcome to RUPP AI Assistant!</h3>

            <p>
              Hello! I can help you explore information about
              the Royal University of Phnom Penh.
            </p>

            <p>
              Ask me about departments, programs, tuition fees,
              admission information, and university services.
            </p>

          </div>
        )}

        {/* Conversation */}
        {messages.map((msg, index) => (
          <div
            key={msg.id || index}
            className={`message ${msg.sender}`}
          >
            <div className="message-content">

              <div className={`message-bubble ${msg.sender}`}>
                <ReactMarkdown>
                  {msg.text}
                </ReactMarkdown>
              </div>

            </div>
          </div>
        ))}

        {/* Typing indicator */}
        {waiting && (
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

      {/* Error message */}
      {error && (
        <div className="chat-error" role="alert">
          {error}
        </div>
      )}

      {/* FAQ suggestions */}
      {randomFaqs.length > 0 && (
        <div className="faq-section">

          <div className="faq-header">

            <span>
              {messages.length === 0
                ? "Suggested Questions"
                : "Quick Questions"}
            </span>

            <button
              type="button"
              onClick={() =>
                setRandomFaqs(getRandomItems(faqs, FAQ_COUNT))
              }
              className="refresh-btn"
              title="Refresh suggestions"
              aria-label="Refresh FAQ suggestions"
              disabled={loading}
            >
              <svg viewBox="0 0 24 24" width="18" height="18">
                <path d="M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08c-.82 2.33-3.04 4-5.65 4-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z" />
              </svg>
            </button>

          </div>

          <div className="faq-grid">

            {randomFaqs.map((question, idx) => (
              <button
                key={`${question}-${idx}`}
                type="button"
                onClick={() => sendMessage(question)}
                className="faq-item"
                disabled={loading}
              >
                {question}
              </button>
            ))}

          </div>
        </div>
      )}

      {/* Input */}
      <div className="chat-input-area">

        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask me anything about RUPP..."
          maxLength={MAX_MESSAGE_LENGTH}
          disabled={loading}
          autoFocus
          aria-label="Type your question"
        />

        {/* Stop button */}
        {loading ? (
          <button
            type="button"
            onClick={stopGenerating}
            className="send-btn stop-btn"
            title="Stop generating"
            aria-label="Stop generating"
          >
            ■
          </button>
        ) : (
          <button
            type="button"
            onClick={() => sendMessage()}
            className="send-btn"
            disabled={!input.trim()}
            title="Send message"
            aria-label="Send message"
          >
            <svg viewBox="0 0 24 24" width="20" height="20">
              <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
            </svg>
          </button>
        )}

      </div>

      {/* <div className="chat-footer">
        AI-generated answers may not always be accurate.
        Please verify important university information.
      </div> */}

    </div>
  );
};

export default ChatbotPopup;