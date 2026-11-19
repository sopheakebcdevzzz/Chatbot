// src/firebase.jsx
import { initializeApp } from "firebase/app";
import { getFirestore } from "firebase/firestore";
import { getAuth, initializeAuth, indexedDBLocalPersistence } from "firebase/auth";

const firebaseConfig = {
  apiKey: "AIzaSyArZ5Xwgkk1iiR33Hp4dqMnBrAeIDrW5Bc",
  authDomain: "fir-chatbot-86d0f.firebaseapp.com",
  projectId: "fir-chatbot-86d0f",
  storageBucket: "fir-chatbot-86d0f.appspot.com",
  messagingSenderId: "778619505688",
  appId: "1:778619505688:web:2b0981696776ccf08e876d"
};

const app = initializeApp(firebaseConfig);
const db = getFirestore(app);

// Initialize Auth only in browser
const auth = typeof window !== "undefined"
  ? initializeAuth(app, { persistence: indexedDBLocalPersistence })
  : null;

export { app, db, auth };
