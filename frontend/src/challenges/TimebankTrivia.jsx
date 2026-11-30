//timebanktrivia.jsx
import { useEffect, useRef, useState } from "react";
import "./TimebankTrivia.css";

export default function TimebankTrivia({ challenge, node, onDone, onNotRegistered }) {
    const [view, setView] = useState(challenge); // latest start()/submit() response
    const [answer, setAnswer] = useState("");
    const [timeLeft, setTimeLeft] = useState(challenge.time_left_s ?? 0);
    const [busy, setBusy] = useState(false);
    const [feedback, setFeedback] = useState(null); // null | "correct" | "wrong"
    const [flashedChoice, setFlashedChoice] = useState(null); // which choice text was tapped

    // client-side anchor for the countdown display -- re-set every time the
    // server gives us a fresh authoritative time_left_s
    const deadlineRef = useRef(Date.now() + (challenge.time_left_s ?? 0) * 1000);

    // same anchor pattern, for the post-failure retry cooldown
    const retryDeadlineRef = useRef(null);
    const [retryLeft, setRetryLeft] = useState(0);

    async function submitAnswer(value) {
        if (busy) return;
        setBusy(true);
        const res = await fetch(`/api/challenge/${node}/submit`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ answer: value }),
        });
        if (res.status === 401) return onNotRegistered?.();
        const data = await res.json();
        if (data.error) {
            setBusy(false);
            return; // transient/bad request -- leave the current view up
        }
        setAnswer("");

        // the countdown's auto-submit has no real tap to attribute this to --
        // apply immediately, no flash
        if (value === null) {
            setView(data);
            setBusy(false);
            if (data.done) onDone?.();
            return;
        }

        // flash the tapped button red/green, then advance after a beat
        setFeedback(data.correct ? "correct" : "wrong");
        setFlashedChoice(value);
        setTimeout(() => {
            setView(data);
            setFeedback(null);
            setFlashedChoice(null);
            setBusy(false);
            if (data.done) onDone?.();
        }, 450);
    }

    // reset the countdown anchor whenever a new authoritative view arrives
    useEffect(() => {
        if (view.status !== "active") return;
        deadlineRef.current = Date.now() + view.time_left_s * 1000;
        setTimeLeft(view.time_left_s);
    }, [view]);

    // ticking display; once it hits 0 force a submit so the server's lazy
    // expiry check can run (no answer to send -- see submit()'s contract)
    useEffect(() => {
        if (view.status !== "active") return;
        const id = setInterval(() => {
            const left = Math.max(0, (deadlineRef.current - Date.now()) / 1000);
            setTimeLeft(left);
            if (left <= 0) {
                clearInterval(id);
                submitAnswer(null);
            }
        }, 100);
        return () => clearInterval(id);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [view]);

    function handleTextSubmit(event) {
        event.preventDefault();
        submitAnswer(answer);
    }

    // retry cooldown countdown, anchored the same way as the live timer
    useEffect(() => {
        if (view.status !== "failed") return;
        retryDeadlineRef.current = Date.now() + view.retry_remaining_s * 1000;
        setRetryLeft(view.retry_remaining_s);
        const id = setInterval(() => {
            const left = Math.max(0, (retryDeadlineRef.current - Date.now()) / 1000);
            setRetryLeft(left);
            if (left <= 0) clearInterval(id);
        }, 100);
        return () => clearInterval(id);
    }, [view]);

    async function restart() {
        if (busy) return;
        setBusy(true);
        const res = await fetch(`/api/challenge/${node}/start`, { method: "POST" });
        if (res.status === 401) return onNotRegistered?.();
        const data = await res.json();
        setBusy(false);
        setView(data);
    }

    if (view.status === "failed") {
        return (
            <div className="challenge">
                <div className="challenge-card">
                    <h2 className="challenge-question">Time's up!</h2>
                    <p className="challenge-feedback">{view.message}</p>
                    <p className="timebank-progress">
                        {view.correct_count} / {view.required_correct} correct
                    </p>
                    <button
                        className="challenge-button"
                        disabled={busy || retryLeft > 0}
                        onClick={restart}
                    >
                        {retryLeft > 0 ? `Try again in ${Math.ceil(retryLeft)}s` : "Try Again"}
                    </button>
                </div>
            </div>
        );
    }

    return (
        <div className="challenge">
            <div className="challenge-card">
                <div className="timebank-bar">
                    <span className="timebank-time">{timeLeft.toFixed(1)}s</span>
                    <span className="timebank-progress">
                        {view.correct_count} / {view.required_correct}
                    </span>
                </div>

                <h2 className="challenge-question">{view.question}</h2>

                {view.choices ? (
                    <div className="timebank-choices">
                        {view.choices.map((choice) => (
                            <button
                                key={choice}
                                type="button"
                                className={
                                    "timebank-choice" +
                                    (flashedChoice === choice ? ` timebank-flash-${feedback}` : "")
                                }
                                disabled={busy}
                                onClick={() => submitAnswer(choice)}
                            >
                                {choice}
                            </button>
                        ))}
                    </div>
                ) : (
                    <form onSubmit={handleTextSubmit}>
                        <input
                            className="challenge-input"
                            value={answer}
                            onChange={(e) => setAnswer(e.target.value)}
                            placeholder="Your answer"
                            disabled={busy}
                        />
                        <button
                            className={"challenge-button" + (feedback ? ` timebank-flash-${feedback}` : "")}
                            type="submit"
                            disabled={busy}
                        >
                            Submit
                        </button>
                    </form>
                )}

                {view.message && <p className="challenge-feedback">{view.message}</p>}
            </div>
        </div>
    );
}
