const canvas = document.createElement("canvas");
canvas.width = 640;
canvas.height = 360;
const pen = canvas.getContext("2d");

window.frame = (number) => {
  pen.fillStyle = "#10243e";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.fillStyle = "#f4b942";
  pen.beginPath();
  pen.arc(60 + number * 11, 180 - 90 * Math.abs(Math.sin(number / 8)), 34, 0, 2 * Math.PI);
  pen.fill();
  pen.fillStyle = "#ffffff";
  pen.font = "28px sans-serif";
  pen.fillText("Transcendental Computer", 150, 320);
  return canvas.toDataURL("image/png");
};
