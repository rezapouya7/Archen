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
