jQuery(function($){
  $(document).on('click','.archen-pick',function(e){
    e.preventDefault();var box=$(this).closest('.archen-img-field');
    var frame=wp.media({title:'عکس نمونه',button:{text:'انتخاب'},library:{type:'image'},multiple:false});
    frame.on('select',function(){var a=frame.state().get('selection').first().toJSON();
      box.find('input').val(a.id);var u=(a.sizes&&a.sizes.thumbnail)?a.sizes.thumbnail.url:a.url;
      box.find('img').attr('src',u).show();box.find('.archen-clear').show();});
    frame.open();
  });
  $(document).on('click','.archen-clear',function(e){e.preventDefault();var box=$(this).closest('.archen-img-field');
    box.find('input').val('');box.find('img').attr('src','').hide();$(this).hide();});
  // reset after AJAX "add term"
  $(document).ajaxComplete(function(ev,xhr,s){if(s&&s.data&&String(s.data).indexOf('action=add-tag')>-1){$('.archen-clear').trigger('click');}});
});
