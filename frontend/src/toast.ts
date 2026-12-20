export const notify = (message: string) =>
  window.dispatchEvent(
    new CustomEvent<string>("finsight-toast", { detail: message }),
  );
