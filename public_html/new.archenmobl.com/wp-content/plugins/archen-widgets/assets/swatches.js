(function($){
  function sync($form){
    $form.find('.archen-sw').each(function(){
      var $sw=$(this),name=$sw.data('attribute'),$sel=$form.find('select[name="'+name+'"]'),val=$sel.val()||'';
      var avail={};$sel.find('option').each(function(){if(this.value)avail[this.value]=!this.disabled;});
      $sw.find('.archen-sw__b').each(function(){var v=$(this).data('value')+'';
        var off=!(v in avail)||avail[v]===false;
        $(this).attr('aria-checked',v===val?'true':'false').toggleClass('is-off',off).attr('aria-disabled',off?'true':'false');});
      var cur=$sw.find('[aria-checked="true"]').attr('title')||'';
      $form.find('.archen-sw-cur[data-for="'+name+'"]').text(cur);
    });
  }
  $(document).on('click','.archen-sw__b',function(){
    var $b=$(this),$form=$b.closest('form.variations_form'),$sel=$form.find('select[name="'+$b.closest('.archen-sw').data('attribute')+'"]');
    var v=$b.data('value')+'';
    if($b.hasClass('is-off')){
      // Not combinable with the current choice: jump to the closest valid combination
      var name=$sel.attr('name'),vars=$form.data('product_variations'),$all=$form.find('.variations select');
      if(vars&&vars.length){
        var cur={};$all.each(function(){cur[this.name]=$(this).val();});
        var best=null,score=-1;
        vars.forEach(function(x){
          var a=x.attributes||{};if(a[name]!==v&&a[name]!=='')return;
          var sc=0;Object.keys(cur).forEach(function(k){if(k!==name&&cur[k]&&a[k]===cur[k])sc++;});
          if(x.is_in_stock!==false)sc+=.5;if(sc>score){score=sc;best=a;}
        });
        if(best){$all.each(function(){var $s=$(this),h=$s.data('attribute_html');if(h)$s.html(h);var w=this.name===name?v:(best[this.name]||cur[this.name]||'');$s.val(w);});$all.trigger('change');return;}
      }
      $all.each(function(){var h=$(this).data('attribute_html');if(h)$(this).html(h);});$all.not($sel).val('');$sel.val(v).trigger('change');
      return;
    }
    $sel.val($sel.val()===v?'':v).trigger('change');
  });
  $(document).on('woocommerce_update_variation_values reset_data','form.variations_form',function(){sync($(this));});
  $(document).on('wc_variation_form','form.variations_form',function(){
    var $f=$(this);
    $f.find('.archen-sw').each(function(){var name=$(this).data('attribute');
      var $lab=$(this).closest('tr').find('th.label label, .label label').first();
      if($lab.length&&!$lab.find('.archen-sw-cur').length){$lab.append(' <span class="archen-sw-cur" data-for="'+name+'"></span>');}});
    sync($f);});
  // Fallback when a combination has no own photo
  $(document).on('found_variation','form.variations_form',function(e,v){
    var $g=$('.woocommerce-product-gallery').first();$g.find('.archen-nophoto').remove();
    var base=(window.archenSw&&archenSw.baseImage)||0;
    if(!v.image_id||+v.image_id===+base){$g.append($('<div class="archen-nophoto" aria-live="polite">').text(archenSw.noPhoto));}
  });
  $(document).on('reset_data','form.variations_form',function(){$('.archen-nophoto').remove();});
})(jQuery);


/* v0.3: colours of the chosen fabric only + live recolour (fabric + wood) of the first photo */
(function($){
  function fabricFilter($f){
    var $c=$f.find('.archen-sw[data-attribute="attribute_pa_color"]');if(!$c.length)return;
    var fab=$f.find('select[name="attribute_pa_fabric"]').val()||'',n=0;
    $c.find('.archen-sw__b').each(function(){var ok=!!fab&&String($(this).data('fabric'))===fab;$(this).toggleClass('is-hidden',!ok);if(ok)n++;});
    $c.addClass('is-ready').toggleClass('is-empty',!n);$c.closest('.archen-sw-wrap').find('.archen-sw-hint').prop('hidden',!!n);
    var $s=$f.find('select[name="attribute_pa_color"]'),cv=$s.val();
    if(cv&&$c.find('.archen-sw__b[data-value="'+cv+'"]').hasClass('is-hidden'))$s.val('').trigger('change');
  }
  var cache={},cl=function(v){return v<0?0:v>1?1:v;};
  function cfg(){return (window.archenSw&&archenSw.rc)||{};}
  function build(src,cb){
    if(cache[src])return cb(cache[src]);
    Promise.all([loadImg(src),loadImg(cfg().fabricMask),loadImg(cfg().woodMask)]).then(function(L3){var im=L3[0];if(!im)return;
      var W=Math.min(1600,im.naturalWidth),H=Math.round(im.naturalHeight*W/im.naturalWidth),c=document.createElement('canvas');c.width=W;c.height=H;
      var x=c.getContext('2d');x.drawImage(im,0,0,W,H);var md=function(m){if(!m)return null;var cc=document.createElement('canvas');cc.width=W;cc.height=H;var xx=cc.getContext('2d');xx.drawImage(m,0,0,W,H);return xx.getImageData(0,0,W,H).data;},FM=md(L3[1]),WM=md(L3[2]);var d=x.getImageData(0,0,W,H).data,fm=new Float32Array(W*H),wm=new Float32Array(W*H),fs=0,fn=0,ws=0,wn=0;
      var fb=cfg().fabric||[],fp=cfg().fabricPoly||[],inp=function(Ps,u,v){return Ps.some(function(P){for(var c=false,a=0,b=P.length-1;a<P.length;b=a++){if(((P[a][1]>v)!==(P[b][1]>v))&&(u<(P[b][0]-P[a][0])*(v-P[a][1])/(P[b][1]-P[a][1])+P[a][0]))c=!c;}return c;});},wb=cfg().wood||[],tb=cfg().woodHi||[],tp=cfg().top||[],tx=cfg().topEx||[],tm=new Uint8Array(W*H),inb=function(B,u,v){return B.some(function(q){return u>q[0]&&u<q[2]&&v>q[1]&&v<q[3];});};
      for(var y=0;y<H;y++)for(var X=0;X<W;X++){var i=y*W+X,u=X/W,v=y/H,r=d[i*4]/255,g=d[i*4+1]/255,b=d[i*4+2]/255,mx=Math.max(r,g,b),mn=Math.min(r,g,b),L=(mx+mn)/2,s=mx-mn;
        var low=cfg().lowPoly&&inp(cfg().lowPoly,u,v),k=cl((L-(low?.06:(cfg().minL||(fp.length?.24:.36))))/.08)*cl(((low?.32:.2)-s)/.06);var lim=fb.length||fp.length;if(b>r+(low?.3:(cfg().blueTol||.03))||(lim&&!(inb(fb,u,v)||inp(fp,u,v))))k=0;if(cfg().fabricEx&&inp(cfg().fabricEx,u,v))k=0;if(cfg().fabCool)k*=cl(((g-r)+.015)/.025)*cl((.06-(b-g))/.02);if(FM)k=FM[i*4]/255;fm[i]=k;if(k>.9){fs+=L;fn++;}
        var wpl=cfg().woodPoly;if(wpl&&inp(wpl,u,v)&&k<.5&&!(cfg().fabricEx&&inp(cfg().fabricEx,u,v))&&!(cfg().woodEx&&inp(cfg().woodEx,u,v))){var wk=cl((s-.05)/.06)*cl((r-b-.03)/.05)*cl(((cfg().woodMaxL||.85)-L)/.08)*(cfg().woodGR?cl((cfg().woodGR-g/(r+.001))/.04):1);if(wk>0){wm[i]=wk;if(wk>.9&&L<.75){ws+=L;wn++;}}continue;}
        if(WM){var wv=WM[i*4]/255;wm[i]=wv;if(wv>.9&&L<.6){ws+=L;wn++;}continue;}
        var inW=wb.some(function(q){return u>q[0]&&u<q[2]&&v>q[1]&&v<q[3];}),hi=tb.some(function(q){return u>q[0]&&u<q[2]&&v>q[1]&&v<q[3];});
        var fe=feather(tp,u,v)*(1-feather(tx,u,v));if(fe>0){wm[i]=fe;tm[i]=1;continue;}
        if((inW||hi)&&r>b+.06&&r>=g){var w=cl((.58-g/(r+.001))/.06)*cl((s-.1)/.08)*cl(((hi?.72:.48)-L)/.08);wm[i]=w;if(w>.9&&L<.48){ws+=L;wn++;}}}
      if(!FM&&!fp.length&&!fb.length)fm=dilate(fm,W,H,1);cache[src]={W:W,H:H,d:d,fm:fm,wm:wm,tm:tm,FL:fn?fs/fn:.66,WL:wn?ws/wn:.24,out:{}};cb(cache[src]);
    });
  }
  function loadImg(u){return new Promise(function(res){if(!u)return res(null);var i=new Image();i.onload=function(){res(i);};i.onerror=function(){res(null);};i.src=u;});}
  function feather(B,u,v){var best=0;B.forEach(function(q){var e=Math.min(u-q[0],q[2]-u,v-q[1],q[3]-v);if(e>0)best=Math.max(best,Math.min(1,e/.012));});return best;}
  function dilate(m,W,H,R){var a=new Float32Array(W*H),b=new Float32Array(W*H),x,y,j,v;for(y=0;y<H;y++)for(x=0;x<W;x++){v=0;for(j=-R;j<=R;j++){var xx=x+j;if(xx>=0&&xx<W&&m[y*W+xx]>v)v=m[y*W+xx];}a[y*W+x]=v;}for(y=0;y<H;y++)for(x=0;x<W;x++){v=0;for(j=-R;j<=R;j++){var yy=y+j;if(yy>=0&&yy<H&&a[yy*W+x]>v)v=a[yy*W+x];}b[y*W+x]=Math.min(1,v*1.15);}return b;}
  function rgb(h){return h?[1,3,5].map(function(j){return parseInt(h.substr(j,2),16);}):null;}
  function paint(o,fh,wh){
    var c=document.createElement('canvas');c.width=o.W;c.height=o.H;var x=c.getContext('2d'),out=x.createImageData(o.W,o.H),od=out.data,d=o.d,F=rgb(fh),Wd=rgb(wh),N=o.W*o.H;
    for(var i=0;i<N;i++){var p0=d[i*4],p1=d[i*4+1],p2=d[i*4+2],L=(Math.max(p0,p1,p2)+Math.min(p0,p1,p2))/510;
      [[o.fm,F,o.FL,1.5],[o.wm,Wd,o.WL,1.3]].forEach(function(a){var k=a[0][i],T=a[1];if(!T||!k)return;var top=a[0]===o.wm&&o.tm[i],Lc=top?Math.min(Math.max(L,a[2]*.6),a[2]*1.35):L,isW=a[0]===o.wm,f=Math.min(a[3],Lc/a[2]),dd=(Lc-a[2])*(isW?45:140);
        p0=p0*(1-k)+Math.max(0,Math.min(255,T[0]*(isW?f:.5+.5*f)+dd))*k;p1=p1*(1-k)+Math.max(0,Math.min(255,T[1]*(isW?f:.5+.5*f)+dd))*k;p2=p2*(1-k)+Math.max(0,Math.min(255,T[2]*(isW?f:.5+.5*f)+dd))*k;});
      od[i*4]=p0;od[i*4+1]=p1;od[i*4+2]=p2;od[i*4+3]=255;}
    x.putImageData(out,0,0);return c.toDataURL('image/jpeg',.88);
  }
  function pick(attr){return $('form.variations_form .archen-sw[data-attribute="'+attr+'"] .archen-sw__b[aria-checked="true"]').data('color')||'';}
  function apply(){
    var $g=$('.aw-gal').first();if(!$g.length||cfg().off)return;
    var $t=$g.find('.thumbs button').first();if($t.length&&$t.attr('aria-pressed')!=='true')return;
    var fh=pick('attribute_pa_color'),wh=((cfg().wood||cfg().woodPoly||cfg().woodMask)?pick('attribute_pa_leg'):''),key=fh+'|'+wh,base=$g.attr('data-base'),$im=$g.find('.stage img').last();
    if(!fh&&!wh){if($im.attr('data-rc'))$im.attr('src',base).removeAttr('data-rc');return;}
    window.__awRcKey=key;build(base,function(o){if(!o.out[key])o.out[key]=paint(o,fh,wh);if(window.__awRcKey!==key)return;$g.find('.stage img').last().attr('src',o.out[key]).attr('data-rc',key);});
  }
  window.archenRecolor=function(rc,src,fh,wh,cb){window.archenSw=window.archenSw||{};var old=archenSw.rc;archenSw.rc=rc||{};build(src,function(o){var k=fh+'|'+wh;if(!o.out[k])o.out[k]=paint(o,fh,wh);archenSw.rc=old;cb(o.out[k]);});};
  function later(){setTimeout(apply,150);}
  $(document).on('woocommerce_update_variation_values reset_data wc_variation_form change','form.variations_form',function(){fabricFilter($(this));});
  $(document).on('woocommerce_update_variation_values found_variation reset_data','form.variations_form',later);
  $(document).on('click','.archen-sw__b',later);
  $(document).on('aw:view','.aw-gal',later);
  $(function(){if($('.archen-sw__b[data-color]').filter(function(){return $(this).data('color');}).length)$('.aw-gal').attr('data-recolor','1');});
})(jQuery);

/* v0.4: click main photo to enlarge */
(function($){
  function close(){$('.archen-lb').remove();$('body').removeClass('archen-lb-on');}
  $(document).on('click','.aw-gal .stage img',function(){
    var src=$(this).closest('.stage').find('img').last().attr('src');if(!src)return;
    close();$('body').addClass('archen-lb-on').append('<div class="archen-lb" role="dialog" aria-modal="true" aria-label="بزرگ‌نمایی عکس"><button type="button" class="archen-lb__x" aria-label="بستن">×</button><img src="'+src+'" alt=""></div>');
  });
  $(document).on('click','.archen-lb',close);
  $(document).on('keydown',function(e){if(e.key==='Escape')close();});
})(jQuery);
