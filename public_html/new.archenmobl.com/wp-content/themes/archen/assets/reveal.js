(function(){var d=document.documentElement;d.classList.add("ar-js");
function go(){var els=document.querySelectorAll(".rv");if(!("IntersectionObserver" in window)){els.forEach(function(e){e.classList.add("on")});return;}
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add("on");io.unobserve(e.target);}})},{threshold:.12,rootMargin:"0px 0px -40px 0px"});
els.forEach(function(e){io.observe(e)});}
document.readyState==="loading"?document.addEventListener("DOMContentLoaded",go):go();})();
