import React, { useState, useEffect } from "react";
import ChatbotPopup from "./ChatbotPopup.jsx";
import "./App.css";


function App() {
  const [showBot, setShowBot] = useState(false);
  const [htmlContent, setHtmlContent] = useState("");
 
  

  useEffect(() => {
    fetch("Royal_University_of_Phnom_Penh.html")
      .then((res) => res.text())
       .then((html) => {
      setHtmlContent(html);
      
    });
  }, []);



  return (
    <div className="container">
      <div className="html-content" dangerouslySetInnerHTML={{ __html: htmlContent }} />
      <div className="chatbot-icon" onClick={() => setShowBot(!showBot)}>
        
         <img src="message-dots-2_36W.png" alt="Chatbot" className="chatbot-img" />
      </div>
      {showBot && <ChatbotPopup onClose={() => setShowBot(false)} />}
    </div>
  );
}

export default App;
