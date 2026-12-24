// Carries a question from the library page to the ask page. It is not put in the address, where
// reloading the page would ask it again.
let pending: string | null = null;

export const setPending = (question: string) => {
  pending = question;
};
export const takePending = () => {
  const question = pending;
  pending = null;
  return question;
};
