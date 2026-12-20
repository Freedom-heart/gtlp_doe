function I = add_text(I,str_list,direction,FontSize)
warning('off');
if nargin<4
    FontSize = 30;
end
text_list = {};
if strcmp(direction,'y')
    I_text = [];
    N = size(I,1);
    n = length(str_list);
    for ii=1:length(str_list)
        str = str_list{ii};
        tmp = rgb2gray(str2im(str,...
            'FontSize',10,'FontName','Nokia Cellphone FC',...
            'FontWeight','bold','FontUnits','pixels',...
            'Color','w','BackgroundColor','k'));
        tmp(tmp<255) = 0;
        tmp = imresize(tmp,FontSize/size(tmp,1),'nearest');
        tmp(tmp>0) = 255;
        if size(tmp,1)>N/n
            tmp = tmp(1:floor(N/n),:);
        end
        pad_sz = round((N/n-size(tmp,1))/2);
        tmp = padarray(tmp,[pad_sz,0]);
        text_list=  [text_list;tmp];
    end
    I_text = MergeCells(1,0,0,0,1,text_list);
    if size(I_text,1)>size(I,1)
        I_text = I_text(1:size(I,1),:);
    elseif size(I_text,1)<size(I,1)
        I_text = [I_text;zeros(size(I,1)-size(I_text,1),size(I_text,2))];
    end
    I = [I_text,I];
elseif strcmp(direction,'x')
    N = size(I,2);
    n = length(str_list);
    for ii=1:length(str_list)
        str = str_list{ii};
        tmp = rgb2gray(str2im(str,...
            'FontSize',10,'FontName','Nokia Cellphone FC',...
            'FontWeight','bold','FontUnits','pixels',...
            'Color','w','BackgroundColor','k'));
        tmp(tmp<255) = 0;
        tmp = imresize(tmp,FontSize/size(tmp,1),'nearest');
        tmp(tmp>0) = 255; 
        if size(tmp,2)>N/n
            tmp = tmp(:,1:floor(N/n));
        end
        pad_sz = round((N/n-size(tmp,2))/2);
        tmp = padarray(tmp,[0,pad_sz]);
        text_list=  [text_list;tmp];
    end
    I_text = MergeCells(n,0,0,0,1,text_list);
    if size(I_text,2)>size(I,2)
        I_text = I_text(:,1:size(I,2));
    elseif size(I_text,2)<size(I,2)
        I_text = [I_text,zeros(size(I_text,1),size(I,2)-size(I_text,2))];
    end
    I = [I_text;I];
end
warning('on');